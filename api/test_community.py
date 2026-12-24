import json

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import Block
from community.models import Conversation, Message, Notification, Problem, ProblemComment, ProblemReaction, Proposal
from community.services import notify
from products.models import Product

from .auth import issue_token


class CommunityApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user("community-owner")
        cls.creator = users.create_user("community-creator")
        cls.reader = users.create_user("community-reader")
        cls.creator.profile.is_creator = True
        cls.creator.profile.save(update_fields=["is_creator"])
        cls.problem = Problem.objects.create(
            owner=cls.owner, title="Household shopping directions", description="How can we share updates?",
            why="We frequently forget an item.",
        )
        cls.product = Product.objects.create(
            creator=cls.creator, name="Household List", state=Product.State.PUBLISHED, open_to_license=True,
        )
        cls.tokens = {user.pk: issue_token(user)[0] for user in (cls.owner, cls.creator, cls.reader)}

    def setUp(self):
        cache.clear()
        self.client = Client(enforce_csrf_checks=True)

    def request(self, method, path, user=None, fields=None):
        kwargs = {"HTTP_AUTHORIZATION": f"Bearer {self.tokens[user.pk]}"} if user else {}
        if fields is not None:
            kwargs.update(data=json.dumps(fields), content_type="application/json")
        return self.client.generic(method, path, **kwargs)

    def test_discovery_and_owner_changes_share_the_website_data(self):
        listing = reverse("api:problems")
        self.assertEqual(self.request("GET", listing + "?q=shopping").json()["data"]["total"], 1)
        self.assertEqual(self.request("GET", listing + "?q=parking").json()["data"]["total"], 0)
        response = self.request("POST", listing, self.reader, {
            "title": "A problem posted in the API", "description": "A new set of issues.", "why": "It matters.",
        })
        self.assertEqual(response.status_code, 201)
        detail = response.headers["Location"]
        problem = Problem.objects.get(pk=response.json()["data"]["id"])
        self.assertEqual(problem.owner, self.reader)
        self.assertContains(Client().get(problem.get_absolute_url()), problem.title)
        self.assertEqual(self.request("PATCH", detail, self.owner, {"title": "Different owner"}).status_code, 404)
        response = self.request("PATCH", detail, self.reader, {"title": "Title edit"})
        self.assertEqual(response.json()["data"]["why"], "It matters.")
        self.assertEqual(response.json()["data"]["title"], "Title edit")
        self.assertEqual(self.request("DELETE", detail, self.reader).status_code, 200)
        self.assertEqual(self.request("GET", detail).status_code, 404)
        self.assertEqual(Client().get(problem.get_absolute_url()).status_code, 404)

    def test_reactions_have_explicit_idempotent_states_and_creator_permissions(self):
        support = reverse("api:problem-reaction", args=(self.problem.pk, ProblemReaction.Kind.SUPPORT))
        solving = reverse("api:problem-reaction", args=(self.problem.pk, ProblemReaction.Kind.SOLVING))
        self.assertEqual(self.request("PUT", support).status_code, 401)
        for _ in range(2):
            self.assertEqual(self.request("PUT", support, self.reader).json()["data"]["active"], True)
        self.assertEqual(ProblemReaction.objects.filter(problem=self.problem, kind=ProblemReaction.Kind.SUPPORT).count(), 1)
        detail = self.request("GET", reverse("api:problem", args=(self.problem.pk,)), self.reader).json()["data"]
        self.assertEqual(detail["reaction_counts"]["support"], 1)
        self.assertEqual(detail["my_reactions"], ["support"])
        self.assertEqual(self.request("PUT", solving, self.reader).status_code, 403)
        self.assertEqual(self.request("PUT", solving, self.creator).status_code, 200)
        for _ in range(2):
            self.assertEqual(self.request("DELETE", support, self.reader).json()["data"]["active"], False)

    def test_comments_scope_nested_replies_and_hide_descendants_of_hidden_comments(self):
        comments = reverse("api:problem-comments", args=(self.problem.pk,))
        root = self.request("POST", comments, self.reader, {"body": "I have a suggestion."})
        self.assertEqual(root.status_code, 201)
        root_id = root.json()["data"]["id"]
        reply = self.request("POST", comments, self.owner, {"body": "Thanks.", "parent_id": root_id})
        self.assertEqual(reply.status_code, 201)
        self.assertEqual(self.request("GET", comments).json()["data"]["total"], 1)
        self.assertEqual(self.request("GET", f"{comments}?parent_id={root_id}").json()["data"]["total"], 1)
        other = Problem.objects.create(owner=self.owner, title="An unrelated problem", description="Another topic.")
        unrelated = reverse("api:problem-comments", args=(other.pk,))
        self.assertEqual(self.request("POST", unrelated, self.reader, {"body": "Reply", "parent_id": root_id}).status_code, 404)
        ProblemComment.objects.filter(pk=root_id).update(is_hidden=True)
        self.assertEqual(self.request("GET", f"{comments}?parent_id={root_id}").status_code, 404)

    def test_proposals_only_link_public_creator_products_and_notify_interest(self):
        ProblemReaction.objects.create(user=self.reader, problem=self.problem, kind=ProblemReaction.Kind.INTEREST)
        proposal_url = reverse("api:problem-proposals", args=(self.problem.pk,))
        data = {"kind": Proposal.Kind.INVITATION, "title": "Try the list", "body": "Add one item.", "product_id": self.product.pk}
        self.assertEqual(self.request("POST", proposal_url, self.reader, data).status_code, 403)
        response = self.request("POST", proposal_url, self.creator, data)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["data"]["product"]["id"], self.product.pk)
        self.assertTrue(Notification.objects.filter(user=self.reader, text__startswith="Try").exists())
        Product.objects.filter(pk=self.product.pk).update(state=Product.State.ARCHIVED)
        self.assertIsNone(self.request("GET", proposal_url).json()["data"]["items"][0]["product"])
        self.assertEqual(self.request("POST", proposal_url, self.creator, data).status_code, 400)

    def test_participant_only_conversations_and_website_interoperability(self):
        conversations = reverse("api:conversations")
        data = {"recipient": self.creator.username, "kind": "license", "product_id": self.product.pk, "body": "Hello maker."}
        self.assertEqual(self.request("POST", conversations, self.reader, {**data, "kind": "purchase"}).status_code, 403)
        response = self.request("POST", conversations, self.reader, data)
        self.assertEqual(response.status_code, 201)
        conversation_id = response.json()["data"]["conversation"]["id"]
        detail = response.headers["Location"]
        messages = reverse("api:conversation-messages", args=(conversation_id,))
        self.assertEqual(self.request("GET", detail, self.owner).status_code, 404)
        self.assertEqual(self.request("GET", messages, self.owner).status_code, 404)
        self.assertEqual(self.request("POST", messages, self.owner, {"body": "Not a participant."}).status_code, 404)
        self.assertEqual(self.request("GET", conversations, self.owner).json()["data"]["total"], 0)
        self.assertEqual(self.request("POST", messages, self.creator, {"body": "Hello tester."}).status_code, 201)
        website = Client()
        website.force_login(self.creator)
        thread = Conversation.objects.get(pk=conversation_id)
        self.assertContains(website.get(thread.get_absolute_url()), "Hello tester.")
        Message.objects.filter(body="Hello tester.").update(is_hidden=True)
        self.assertEqual(self.request("GET", messages, self.reader).json()["data"]["total"], 1)
        Block.objects.create(blocker=self.creator, blocked=self.reader)
        self.assertFalse(self.request("GET", detail, self.reader).json()["data"]["can_reply"])
        self.assertEqual(self.request("POST", messages, self.reader, {"body": "Blocked."}).status_code, 403)

    def test_notifications_are_private_and_offer_reusable_targets(self):
        notification = notify(self.reader, "A new reply", self.problem.get_absolute_url() + "#comment-1")
        notes = reverse("api:notifications")
        read = reverse("api:notification-read", args=(notification.pk,))
        self.assertEqual(self.request("POST", read, self.owner).status_code, 404)
        self.assertEqual(self.request("GET", notes, self.owner).json()["data"]["total"], 0)
        result = self.request("GET", notes + "?show=unread", self.reader).json()["data"]
        self.assertEqual(result["unread_count"], 1)
        self.assertEqual(result["items"][0]["target"], {
            "url": reverse("api:problem", args=(self.problem.pk,)), "fragment": "comment-1",
        })
        marked = self.request("POST", read, self.reader).json()["data"]["read_at"]
        self.assertIsNotNone(marked)
        self.assertEqual(self.request("POST", read, self.reader).json()["data"]["read_at"], marked)
        self.assertEqual(self.request("GET", notes + "?show=unread", self.reader).json()["data"]["total"], 0)

    def test_private_api_does_not_use_browser_session_cookies(self):
        self.client.force_login(self.reader)
        self.assertEqual(self.request("GET", reverse("api:conversations")).status_code, 401)
        self.assertEqual(self.request("POST", reverse("api:problems"), fields={
            "title": "Use a bearer token", "description": "The website has its own session.",
        }).status_code, 401)
