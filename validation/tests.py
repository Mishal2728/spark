from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Block
from community.models import Notification
from products.models import Product, ProductActivity, ProductVisitor

from .models import Contribution, Feedback, Reply, SuggestionVote
from .services import validation_metrics


class ValidationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.creator = user_model.objects.create_user(username="maker")
        cls.tester = user_model.objects.create_user(username="tester")
        cls.visitor = user_model.objects.create_user(username="visitor")
        cls.product = Product.objects.create(
            creator=cls.creator, name="Pantry List", state=Product.State.PUBLISHED,
            open_to_purchase=True, published_at=timezone.now(),
        )
        cls.feedback_url = reverse("validation:submit", args=(cls.product.pk,))
        cls.analytics_url = reverse("validation:analytics", args=(cls.product.pk,))

    def setUp(self):
        cache.clear()

    def send_feedback(self, *, tried="yes", usefulness=4, body="Adding an item was simple."):
        step_one = self.client.post(self.feedback_url, {
            "tried": tried, "test_context": "I added tomatoes.",
        })
        self.assertRedirects(step_one, f"{self.feedback_url}?step=reflect")
        response = self.client.post(step_one.url, {
            "usefulness": usefulness, "clarity": 5, "satisfaction": 4,
            "solves_problem": "yes", "purchase_interest": "no",
            "body": body, "issues": "Private notes about editing.",
        })
        self.assertEqual(response.status_code, 302)
        return response

    def assert_public_listing_includes(self, tab, text):
        response = self.client.get(self.product.get_absolute_url(), {"tab": tab})
        self.assertContains(response, text)

    def test_feedback_requires_context_and_excludes_private_answers_from_public_thread(self):
        self.assertEqual(self.client.get(self.feedback_url).status_code, 302)
        self.client.force_login(self.tester)
        self.assertContains(
            self.client.post(f"{self.feedback_url}?step=reflect", {"usefulness": 4, "clarity": 5, "satisfaction": 4}),
            "Did you try this product?",
        )
        self.assertFalse(Feedback.objects.exists())

        response = self.send_feedback()
        feedback = Feedback.objects.get()
        self.assertTrue(feedback.tried)
        self.assertFalse(feedback.purchase_interest)
        self.assertTrue(Notification.objects.filter(user=self.creator, url=response.url).exists())
        self.assertContains(self.client.get(response.url), "Private notes about editing.")
        self.client.force_login(self.creator)
        self.assertContains(self.client.get(response.url), "Private notes about editing.")
        self.assertEqual(self.client.get(self.feedback_url).status_code, 403)

        self.client.force_login(self.visitor)
        thread = self.client.get(response.url)
        self.assertContains(thread, "Adding an item was simple.")
        self.assertContains(thread, "Self-reported trial")
        self.assertNotContains(thread, "Private notes about editing.")
        self.assert_public_listing_includes("feedback", "Adding an item was simple.")

    def test_updates_replace_previous_feedback_and_analytics_keep_response_counts(self):
        self.client.force_login(self.tester)
        self.send_feedback()
        self.send_feedback(tried="no", usefulness=3)
        self.assertEqual(Feedback.objects.filter(author=self.tester).count(), 1)
        self.client.force_login(self.visitor)
        self.send_feedback(tried="yes", usefulness=5)
        ProductVisitor.objects.create(
            product=self.product, identifier="one-session", views=3, last_viewed_at=timezone.now()
        )
        ProductActivity.objects.create(product=self.product, user=self.visitor, kind=ProductActivity.Kind.TEST)
        ProductActivity.objects.create(product=self.product, user=self.tester, kind=ProductActivity.Kind.INTEREST)
        metrics = validation_metrics(self.product)
        self.assertEqual(metrics["views"], 3)
        self.assertEqual(metrics["unique_visitors"], 1)
        self.assertEqual(metrics["interested"], 1)
        self.assertEqual(metrics["testers"], 1)
        self.assertEqual(metrics["feedback_count"], 2)
        self.assertEqual(metrics["usefulness_average"], 4)
        self.assertEqual(metrics["usefulness_count"], 2)
        self.assertEqual(metrics["purchase_interest"], 0)
        self.assertEqual(metrics["purchase_responses"], 2)
        self.assertEqual(self.client.get(self.analytics_url).status_code, 404)
        self.client.force_login(self.creator)
        self.assertContains(self.client.get(self.analytics_url), "4.0/5 from 2 responses")

    def test_review_edits_update_existing_review(self):
        self.client.force_login(self.tester)
        url = reverse("validation:contribute", args=(self.product.pk, "reviews"))
        initial = self.client.post(url, {"title": "Helpful", "rating": 5, "body": "I liked the list."})
        self.assertEqual(initial.status_code, 302)
        updated = self.client.post(url, {"title": "One snag", "rating": 3, "body": "Editing takes longer."})
        self.assertEqual(updated.url, initial.url)
        entry = Contribution.objects.get(kind=Contribution.Kind.REVIEW)
        self.assertEqual(entry.rating, 3)
        self.assert_public_listing_includes("reviews", "One snag")
        self.assertEqual(self.client.post(url, {"title": "Invalid", "rating": 6, "body": "Wrong."}).status_code, 200)
        entry.refresh_from_db()
        self.assertEqual(entry.rating, 3)

    def test_feature_suggestion_votes_status_and_nested_replies(self):
        self.client.force_login(self.tester)
        url = reverse("validation:contribute", args=(self.product.pk, "suggestions"))
        response = self.client.post(url, {
            "kind": Contribution.Kind.FEATURE, "title": "Sort by aisle", "body": "Group groceries by aisle."
        })
        self.assertEqual(response.status_code, 302)
        entry = Contribution.objects.get(title="Sort by aisle")
        vote_url = reverse("validation:vote", args=(entry.pk,))
        status_url = reverse("validation:status", args=(entry.pk,))
        self.assertEqual(self.client.post(vote_url, {"vote": "add"}).status_code, 403)
        self.assertEqual(self.client.post(status_url, {"status": "implemented"}).status_code, 403)

        self.client.force_login(self.visitor)
        self.assertEqual(self.client.post(vote_url, {"vote": "add"}).status_code, 302)
        self.client.post(vote_url, {"vote": "add"})
        self.assertEqual(SuggestionVote.objects.filter(contribution=entry).count(), 1)
        self.assertContains(self.client.get(response.url), "1 vote")
        self.client.post(vote_url, {"vote": "remove"})
        self.assertFalse(SuggestionVote.objects.exists())
        self.assert_public_listing_includes("suggestions", "Sort by aisle")

        self.client.force_login(self.creator)
        self.assertEqual(self.client.post(status_url, {"status": "implemented"}).status_code, 302)
        entry.refresh_from_db()
        self.assertEqual(entry.status, Contribution.Status.IMPLEMENTED)
        self.assertTrue(Notification.objects.filter(user=self.tester, text__icontains="implemented").exists())
        self.client.post(response.url, {"body": "We added this in the beta."})
        parent = Reply.objects.get(contribution=entry)
        self.client.force_login(self.tester)
        reply = self.client.post(response.url, {"body": "I tried it and it worked.", "parent": parent.pk})
        self.assertEqual(reply.status_code, 302)
        child = parent.children.get()
        self.assertContains(self.client.get(reply.url), f'id="reply-{child.pk}"')
        self.assertContains(self.client.get(reply.url), "Reply to maker")
        self.assertEqual(validation_metrics(self.product)["feature_request_count"], 1)

    def test_blocked_or_archived_product_rejects_new_writes(self):
        self.client.force_login(self.tester)
        Block.objects.create(blocker=self.creator, blocked=self.tester)
        self.assertEqual(self.client.post(self.feedback_url, {"tried": "yes"}).status_code, 403)
        self.product.state = Product.State.ARCHIVED
        self.product.save(update_fields=("state",))
        self.assertEqual(self.client.get(self.feedback_url).status_code, 404)
