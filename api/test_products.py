from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from PIL import Image

from accounts.models import Block
from community.models import Notification
from products.models import Category, Product, ProductActivity
from validation.models import Contribution, Feedback, Reply, SuggestionVote

from .auth import issue_token


class ProductApiTests(TestCase):
    def setUp(self):
        cache.clear()
        users = get_user_model().objects
        self.owner = users.create_user("api-maker")
        self.owner.profile.is_creator = True
        self.owner.profile.save(update_fields=["is_creator"])
        self.reader = users.create_user("api-reader")
        self.other = users.create_user("api-other")
        self.category = Category.objects.create(name="API category")
        self.product = Product.objects.create(
            name="Field Kit", creator=self.owner, category=self.category, summary="Planning tools for field tests",
            state=Product.State.PUBLISHED, status=Product.Stage.LAUNCHED, description="Record each pass.",
            open_to_purchase=True,
        )
        self.owner_client = self.bearer_client(self.owner)
        self.reader_client = self.bearer_client(self.reader)
        self.other_client = self.bearer_client(self.other)

    def bearer_client(self, user):
        secret, _ = issue_token(user)
        return Client(enforce_csrf_checks=True, HTTP_AUTHORIZATION=f"Bearer {secret}")

    def product_route(self, label="product"):
        return reverse(f"api:{label}", args=(self.product.slug,))

    def send_json(self, client, method, url, value):
        return getattr(client, method)(url, data=value, content_type="application/json")

    def test_product_lifecycle_shares_web_visibility_and_validates_patch(self):
        collection = reverse("api:products")
        self.assertEqual(self.send_json(self.client, "post", collection, {"name": "Test draft"}).status_code, 401)
        self.assertEqual(self.send_json(self.reader_client, "post", collection, {"name": "Test draft"}).status_code, 403)
        response = self.send_json(self.owner_client, "post", collection, {"name": "Test draft"})
        self.assertEqual(response.status_code, 201, response.content)
        draft = response.json()["data"]
        self.assertEqual(draft["state"], "draft")
        self.assertEqual(draft["status"], "idea")
        self.assertTrue(draft["seeking_feedback"])
        self.assertEqual(self.client.get(draft["url"]).status_code, 404)
        self.assertEqual(self.other_client.get(draft["url"]).status_code, 404)
        self.assertEqual(self.owner_client.get(draft["url"]).status_code, 200)
        self.assertEqual(self.other_client.patch(draft["url"], {}, content_type="application/json").status_code, 403)
        self.other.profile.is_creator = True
        self.other.profile.save(update_fields=["is_creator"])
        self.assertEqual(self.other_client.patch(draft["url"], {}, content_type="application/json").status_code, 404)
        self.assertEqual(self.send_json(self.owner_client, "patch", draft["url"], {"publish": True}).status_code, 400)
        result = self.send_json(self.owner_client, "patch", draft["url"], {
            "publish": True, "category": self.category.pk, "summary": "A small but useful tool.",
            "description": "Use this to collect notes.", "status": "beta",
        })
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(result.json()["data"]["name"], "Test draft")
        self.assertEqual(result.json()["data"]["state"], "published")
        self.assertEqual(result.json()["data"]["category"]["id"], self.category.pk)
        draft_product = Product.objects.get(pk=draft["id"])
        self.assertContains(self.client.get(draft_product.get_absolute_url()), "Test draft")
        self.assertEqual(self.owner_client.post(reverse("api:product-archive", args=[draft_product.slug])).status_code, 200)
        self.assertEqual(self.client.get(draft["url"]).status_code, 404)
        self.assertEqual(self.owner_client.delete(draft["url"]).status_code, 200)
        self.assertFalse(Product.objects.filter(pk=draft["id"]).exists())

    def test_search_category_count_and_membership_share_public_state(self):
        Product.objects.create(name="Hidden idea", creator=self.owner, category=self.category)
        response = self.client.get(reverse("api:categories"))
        matching = next(item for item in response.json()["data"]["items"] if item["id"] == self.category.pk)
        self.assertEqual(matching["product_count"], 1)
        collection = reverse("api:products")
        result = self.client.get(collection, {"q": "planning", "category": self.category.slug, "sort": "popular"})
        self.assertEqual([item["id"] for item in result.json()["data"]["items"]], [self.product.pk])
        self.assertEqual(self.client.get(collection, {"mine": "true"}).status_code, 401)
        owned = self.owner_client.get(collection, {"mine": "true", "state": "draft"}).json()["data"]
        self.assertEqual([item["name"] for item in owned["items"]], ["Hidden idea"])
        self.assertEqual(self.reader_client.head(self.product_route()).status_code, 200)
        self.assertFalse(self.product.visitors.exists())

    def test_activity_and_updates_are_idempotent_and_notify_website_users(self):
        url = reverse("api:product-activity", args=(self.product.slug, ProductActivity.Kind.FOLLOW))
        self.assertEqual(self.owner_client.put(url).status_code, 403)
        for _ in range(2):
            self.assertEqual(self.reader_client.put(url).status_code, 200)
        self.assertEqual(ProductActivity.objects.filter(user=self.reader, product=self.product).count(), 1)
        result = self.send_json(self.owner_client, "post", self.product_route("product-updates"), {
            "title": "New checklist", "body": "The checklist has been simplified.",
        })
        self.assertEqual(result.status_code, 201, result.content)
        self.assertTrue(Notification.objects.filter(user=self.reader, text__contains=self.product.name).exists())
        self.assertEqual(self.reader_client.delete(url).status_code, 200)
        self.assertFalse(ProductActivity.objects.filter(user=self.reader, product=self.product).exists())
        Block.objects.create(blocker=self.owner, blocked=self.reader)
        self.assertEqual(self.reader_client.put(url).status_code, 403)

    def test_uploaded_draft_media_is_authorized_and_validated(self):
        with TemporaryDirectory() as directory, self.settings(PRODUCT_MEDIA_ROOT=directory):
            draft = Product.objects.create(name="Private kit", creator=self.owner)
            url = reverse("api:product-upload", args=(draft.slug,))
            stream = BytesIO()
            Image.new("RGB", (6, 6), "blue").save(stream, format="PNG")
            image = SimpleUploadedFile("test.png", stream.getvalue(), content_type="image/png")
            response = self.owner_client.post(url, {"kind": "cover", "image": image})
            self.assertEqual(response.status_code, 201, response.content)
            path = response.json()["data"]["url"]
            self.assertEqual(self.client.get(path).status_code, 404)
            self.assertEqual(self.reader_client.get(path).status_code, 404)
            owner_image = self.owner_client.get(path)
            self.assertEqual(owner_image.status_code, 200)
            self.assertEqual(owner_image["Content-Type"], "image/png")
            owner_image.close()
            self.assertEqual(self.reader_client.delete(path).status_code, 403)
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.owner_client.delete(path).status_code, 200)
            self.assertEqual(self.owner_client.get(path).status_code, 404)

    def test_structured_feedback_private_fields_and_creator_analytics(self):
        url = self.product_route("product-feedback")
        feedback = {
            "tried": True, "usefulness": 4, "clarity": 5, "satisfaction": 3,
            "body": "Worked on the second attempt.", "issues": "A detail for the maker", "purchase_interest": False,
        }
        self.assertEqual(self.send_json(self.owner_client, "put", url, feedback).status_code, 403)
        self.assertEqual(self.send_json(self.reader_client, "put", url, {**feedback, "tried": "yes"}).status_code, 400)
        response = self.send_json(self.reader_client, "put", url, feedback)
        self.assertEqual(response.status_code, 201, response.content)
        item = response.json()["data"]
        self.assertEqual(item["issues"], feedback["issues"])
        self.assertEqual(self.send_json(self.reader_client, "put", url, feedback).status_code, 200)
        self.assertEqual(Feedback.objects.filter(product=self.product).count(), 1)
        for reader in (self.client, self.other_client):
            self.assertNotIn("issues", reader.get(item["url"]).json()["data"])
            self.assertNotIn("purchase_interest", reader.get(url).json()["data"]["items"][0])
        self.assertEqual(self.owner_client.get(item["url"]).json()["data"]["issues"], feedback["issues"])
        self.assertEqual(self.other_client.get(self.product_route("product-analytics")).status_code, 404)
        metrics = self.owner_client.get(self.product_route("product-analytics")).json()["data"]["metrics"]
        self.assertEqual(metrics["usefulness_average"], 4)
        self.assertEqual(metrics["usefulness_count"], 1)

    def test_review_suggestion_thread_and_vote_share_records(self):
        url = self.product_route("product-contributions")
        review = {"kind": "review", "title": "Works", "body": "Did a field test.", "rating": 5}
        self.assertEqual(self.send_json(self.reader_client, "post", url, review).status_code, 201)
        self.assertEqual(self.send_json(self.reader_client, "post", url, {**review, "rating": 4}).status_code, 200)
        self.assertEqual(Contribution.objects.filter(product=self.product, kind="review").count(), 1)
        response = self.send_json(self.reader_client, "post", url, {
            "kind": "feature", "title": "Add a checklist", "body": "An optional final checklist.",
        })
        self.assertEqual(response.status_code, 201, response.content)
        item = response.json()["data"]
        vote = reverse("api:contribution-vote", args=[item["id"]])
        self.assertEqual(self.reader_client.put(vote).status_code, 403)
        for _ in range(2):
            self.assertTrue(self.other_client.put(vote).json()["data"]["viewer_voted"])
        self.assertEqual(SuggestionVote.objects.filter(contribution_id=item["id"]).count(), 1)
        reply = self.send_json(self.owner_client, "post", item["replies_url"], {"body": "Thanks. We're planning this."})
        self.assertEqual(reply.status_code, 201, reply.content)
        parent = reply.json()["data"]["id"]
        response = self.send_json(self.reader_client, "post", item["replies_url"], {"body": "Glad to hear!", "parent_id": parent})
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Reply.objects.filter(contribution_id=item["id"], parent_id=parent).count(), 1)
        status = reverse("api:contribution-status", args=[item["id"]])
        self.assertEqual(self.send_json(self.reader_client, "put", status, {"status": "planned"}).status_code, 403)
        response = self.send_json(self.owner_client, "put", status, {"status": "planned"})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["data"]["status"], "planned")
        self.assertTrue(Notification.objects.filter(user=self.reader, text__contains="now planned").exists())
