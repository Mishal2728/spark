from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import Block
from products.models import Product
from .models import Conversation, Message, Notification, Problem, ProblemComment, ProblemReaction, Proposal
from .services import notify


class CommunityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.poster = users.create_user("housemate")
        cls.creator = users.create_user("maker")
        cls.reader = users.create_user("tester")
        cls.other = users.create_user("neighbor")
        cls.creator.profile.is_creator = True
        cls.creator.profile.save()
        cls.product = Product.objects.create(
            creator=cls.creator, name="Pantry List", state=Product.State.PUBLISHED,
            open_to_license=True, seeking_collaborators=True,
        )
        cls.problem = Problem.objects.create(
            owner=cls.poster, title="Shared shopping gets messy", description="We miss last-minute changes.",
        )

    def setUp(self):
        cache.clear()

    def test_anonymous_discovery_search_and_private_actions(self):
        self.assertContains(self.client.get(reverse("community:problems"), {"q": "shopping"}), self.problem.title)
        self.assertNotContains(self.client.get(reverse("community:problems"), {"q": "furniture"}), self.problem.title)
        self.assertContains(self.client.get(self.problem.get_absolute_url()), self.problem.description)
        self.assertEqual(self.client.get(reverse("community:problem_create")).status_code, 302)
        self.assertEqual(self.client.get(reverse("community:inbox")).status_code, 302)
        self.assertEqual(self.client.get(reverse("community:notifications")).status_code, 302)

    def test_post_edit_and_archive_is_owner_only(self):
        self.client.force_login(self.poster)
        response = self.client.post(reverse("community:problem_create"), {
            "title": "My stairs are slippery",
            "description": "Rain collects by the doorway.",
            "why": "Someone might slip.",
        })
        posted = Problem.objects.get(title="My stairs are slippery")
        self.assertRedirects(response, posted.get_absolute_url())
        self.assertEqual(posted.owner, self.poster)
        edit = reverse("community:problem_edit", args=[posted.pk])
        archive = reverse("community:problem_archive", args=[posted.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(edit, {"title": "Changed"}).status_code, 404)
        self.assertEqual(self.client.post(archive).status_code, 404)
        self.client.force_login(self.poster)
        self.assertEqual(self.client.get(edit).status_code, 200)
        self.assertRedirects(self.client.post(edit, {
            "title": "Slippery steps", "description": "Rain collects by the doorway.",
        }), posted.get_absolute_url())
        posted.refresh_from_db()
        self.assertEqual(posted.title, "Slippery steps")
        self.assertRedirects(self.client.post(archive), reverse("community:problems"))
        self.assertEqual(self.client.get(posted.get_absolute_url()).status_code, 404)

    def test_unique_reactions_and_creator_interest(self):
        self.client.force_login(self.reader)
        support = reverse("community:problem_react", args=[self.problem.pk, "support"])
        solving = reverse("community:problem_react", args=[self.problem.pk, "solving"])
        self.assertEqual(self.client.get(support).status_code, 405)
        self.assertRedirects(self.client.post(support), self.problem.get_absolute_url())
        self.assertEqual(ProblemReaction.objects.filter(problem=self.problem, kind="support").count(), 1)
        self.assertContains(self.client.get(self.problem.get_absolute_url()), "Support (1)")
        self.assertEqual(self.client.post(solving).status_code, 403)
        self.assertRedirects(self.client.post(support), self.problem.get_absolute_url())
        self.assertFalse(ProblemReaction.objects.filter(problem=self.problem, kind="support").exists())
        self.client.force_login(self.creator)
        self.assertRedirects(self.client.post(solving), self.problem.get_absolute_url())
        self.assertTrue(ProblemReaction.objects.filter(problem=self.problem, kind="solving").exists())

    def test_replies_are_scoped_to_problem_and_notify_the_author(self):
        self.client.force_login(self.reader)
        response = self.client.post(reverse("community:problem_discuss", args=[self.problem.pk]), {
            "body": "Have you tried sharing a shopping list?",
        })
        root = ProblemComment.objects.get()
        self.assertContains(self.client.get(response.url), root.body)
        self.assertTrue(Notification.objects.filter(user=self.poster, url=response.url).exists())

        elsewhere = Problem.objects.create(owner=self.creator, title="One more problem", description="Another place.")
        unrelated_reply = reverse("community:problem_reply", args=[elsewhere.pk, root.pk])
        self.assertEqual(self.client.post(unrelated_reply, {"body": "Wrong thread"}).status_code, 404)

        self.client.force_login(self.poster)
        reply = reverse("community:problem_reply", args=[self.problem.pk, root.pk])
        response = self.client.post(reply, {"body": "Yes, sharing it is where we need help."})
        posted = ProblemComment.objects.get(parent=root)
        self.assertContains(self.client.get(response.url), posted.body)
        self.assertTrue(Notification.objects.filter(user=self.reader, url=response.url).exists())

    def test_public_members_can_suggest_a_solution_without_a_creator_profile(self):
        self.client.force_login(self.reader)
        route = reverse("community:proposal_create", args=[self.problem.pk])
        response = self.client.post(route, {
            "kind": Proposal.Kind.SOLUTION,
            "title": "Add a shared widget",
            "body": "Show the next item on the home screen.",
            "product": self.product.pk,
        })
        proposal = Proposal.objects.get()
        self.assertEqual(proposal.creator, self.reader)
        self.assertIsNone(proposal.product)
        self.assertContains(self.client.get(response.url), proposal.title)

    def test_creator_proposals_and_test_invites_link_only_owned_public_products(self):
        route = reverse("community:proposal_create", args=[self.problem.pk])
        data = {
            "kind": Proposal.Kind.INVITATION,
            "title": "Test the first beta",
            "body": "Try adding one last-minute item.",
            "product": self.product.pk,
        }
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(route, data).status_code, 403)
        self.client.post(reverse("community:problem_react", args=[self.problem.pk, "interest"]))
        Block.objects.create(blocker=self.other, blocked=self.creator)
        ProblemReaction.objects.create(problem=self.problem, user=self.other, kind=ProblemReaction.Kind.INTEREST)

        draft = Product.objects.create(creator=self.creator, name="Unfinished draft")
        other_product = Product.objects.create(creator=self.other, name="Other", state=Product.State.PUBLISHED)
        self.client.force_login(self.creator)
        for unavailable in (draft, other_product):
            response = self.client.post(route, {**data, "product": unavailable.pk})
            self.assertEqual(response.status_code, 200)
            self.assertFalse(Proposal.objects.exists())
        response = self.client.post(route, data)
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get(response.url), "Try Pantry List")
        self.assertTrue(Notification.objects.filter(user=self.reader, url=response.url).exists())
        self.assertFalse(Notification.objects.filter(user=self.other).exists())

    def test_inquiry_reuses_thread_and_does_not_expose_private_messages(self):
        route = reverse("community:contact", args=[self.creator.username])
        route = f"{route}?product={self.product.pk}&kind=license"
        self.client.force_login(self.reader)
        self.assertContains(self.client.get(route), "Licensing about Pantry List")
        self.assertFalse(Conversation.objects.exists())
        self.client.post(route, {"body": "Could we license this for the neighborhood group?"})
        response = self.client.post(route, {"body": "We can share more details."})
        thread = Conversation.objects.get()
        self.assertRedirects(response, thread.get_absolute_url())
        self.assertEqual(thread.kind, Conversation.Kind.LICENSE)
        self.assertEqual(thread.entries.count(), 2)

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(thread.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.post(thread.get_absolute_url(), {"body": "I am not a participant."}).status_code, 404)
        self.assertNotContains(self.client.get(reverse("community:inbox")), "license this")
        self.client.force_login(self.creator)
        self.assertContains(self.client.get(reverse("community:inbox")), "Pantry List")
        self.assertContains(self.client.get(thread.get_absolute_url()), "Could we license")
        self.assertRedirects(self.client.post(thread.get_absolute_url(), {"body": "Tell me more."}), thread.get_absolute_url())
        self.assertTrue(Notification.objects.filter(user=self.reader, url=thread.get_absolute_url()).exists())

    def test_blocking_disables_existing_replies_and_new_contacts_in_either_direction(self):
        route = reverse("community:contact", args=[self.creator.username])
        self.client.force_login(self.reader)
        self.client.post(route, {"body": "Can we talk?"})
        thread = Conversation.objects.get()
        Block.objects.create(blocker=self.creator, blocked=self.reader)
        self.assertEqual(self.client.post(route, {"body": "Still there?"}).status_code, 403)
        self.assertEqual(self.client.post(thread.get_absolute_url(), {"body": "Poking again."}).status_code, 403)
        self.client.force_login(self.creator)
        self.assertEqual(self.client.post(thread.get_absolute_url(), {"body": "Reply"}).status_code, 403)
        self.assertEqual(Message.objects.count(), 1)

    def test_inquiries_reject_invalid_recipient_wrong_kind_and_unavailable_product(self):
        self.client.force_login(self.reader)
        route = reverse("community:contact", args=[self.creator.username])
        body = {"body": "Inquiry"}
        self.assertEqual(self.client.post(f"{route}?product={self.product.pk}&kind=purchase", body).status_code, 403)
        self.assertEqual(self.client.post(f"{route}?kind=license", body).status_code, 404)
        self.assertEqual(self.client.post(f"{route}?product=not-a-number", body).status_code, 404)
        wrong_recipient = reverse("community:contact", args=[self.other.username])
        self.assertEqual(self.client.post(f"{wrong_recipient}?product={self.product.pk}", body).status_code, 404)
        self.assertEqual(Conversation.objects.count(), 0)

    def test_notification_reads_are_private_and_redirect_only_locally(self):
        note = notify(self.reader, "A problem was posted.", self.problem.get_absolute_url())
        offsite = notify(self.reader, "Example.", "//example.com")
        self.assertEqual(offsite.url, "")
        read = reverse("community:notification_read", args=[note.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(read).status_code, 404)
        self.client.force_login(self.reader)
        self.assertContains(self.client.get(reverse("community:notifications")), note.text)
        self.assertEqual(self.client.get(read).status_code, 405)
        self.assertRedirects(self.client.post(read), self.problem.get_absolute_url())
        note.refresh_from_db()
        self.assertIsNotNone(note.read_at)
        self.client.post(reverse("community:notifications_read_all"))
        self.assertFalse(Notification.objects.filter(user=self.reader, read_at__isnull=True).exists())

    def test_state_changes_require_csrf_tokens(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.reader)
        self.assertEqual(client.post(reverse("community:problem_create"), {"title": "No token"}).status_code, 403)
