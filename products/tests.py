from datetime import timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from community.models import Notification

from .models import Category, Product, ProductActivity, ProductMedia
from .services import product_metrics


class ProductWorkflowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.creator = get_user_model().objects.create_user("product-maker", password="Testing-password-99")
        self.creator.profile.is_creator = True
        self.creator.profile.save(update_fields=["is_creator"])
        self.visitor = get_user_model().objects.create_user("product-tester", password="Testing-password-99")
        self.category = Category.objects.create(name="Household work")
        self.product = Product.objects.create(
            name="Shopping List", creator=self.creator, category=self.category, summary="Keep errands together.",
            description="A shopping list shared across phones.", status=Product.Stage.BETA,
            state=Product.State.PUBLISHED, availability=Product.Availability.OPEN,
            access_url="https://example.com/", seeking_testers=True,
        )

    def test_draft_edit_publish_and_moderated_visibility(self):
        create = reverse("products:create")
        self.assertEqual(self.client.post(create, {"name": "Private idea"}).status_code, 302)
        self.client.force_login(self.visitor)
        self.assertEqual(self.client.post(create, {"name": "Private idea"}).status_code, 403)
        self.client.force_login(self.creator)
        response = self.client.post(create, {"name": "Private idea", "intent": "save", "status": "idea", "availability": "upcoming"})
        draft = Product.objects.get(name="Private idea")
        self.assertRedirects(response, draft.get_absolute_url())
        self.assertEqual(draft.state, Product.State.DRAFT)
        edit = reverse("products:edit", args=[draft.slug])
        self.client.force_login(self.visitor)
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(edit).status_code, 403)
        self.visitor.profile.is_creator = True
        self.visitor.profile.save(update_fields=["is_creator"])
        self.assertEqual(self.client.get(edit).status_code, 404)
        self.client.force_login(self.creator)
        fields = {
            "name": draft.name, "intent": "publish", "status": "beta", "availability": "open",
            "category": self.category.pk, "summary": "A short summary", "description": "A detailed description",
        }
        self.assertEqual(self.client.post(edit, {**fields, "website": "javascript:alert(1)"}).status_code, 200)
        draft.refresh_from_db()
        self.assertEqual(draft.state, Product.State.DRAFT)
        self.assertRedirects(self.client.post(edit, fields), draft.get_absolute_url())
        draft.refresh_from_db()
        self.assertEqual(draft.state, Product.State.PUBLISHED)
        self.assertIsNotNone(draft.published_at)
        Product.objects.filter(pk=draft.pk).update(is_hidden=True)
        self.assertEqual(self.client.post(edit, fields).status_code, 302)
        self.assertTrue(Product.objects.get(pk=draft.pk).is_hidden)
        self.client.logout()
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 404)

    def test_discovery_filters_and_real_views(self):
        discover = reverse("products:discover")
        for params in (
            {"q": "errands", "stage": "beta", "collection": "testers"},
            {"sort": "trending"}, {"sort": "popular"},
        ):
            self.assertContains(self.client.get(discover, params), self.product.name)
        self.assertContains(self.client.get(self.category.get_absolute_url()), self.product.name)
        self.assertNotContains(self.client.get(discover, {"stage": "launched"}), self.product.name)
        self.product.published_at = timezone.now() - timedelta(days=120)
        self.product.status = Product.Stage.LAUNCHED
        self.product.save(update_fields=["published_at", "status"])
        self.assertContains(self.client.get(discover, {"collection": "launched"}), self.product.name)
        self.assertEqual(self.client.get(self.product.get_absolute_url()).status_code, 200)
        self.assertEqual(self.client.get(self.product.get_absolute_url()).status_code, 200)
        self.assertEqual(product_metrics(self.product)["views"], 2)
        self.assertEqual(product_metrics(self.product)["unique_visitors"], 1)
        self.client.force_login(self.visitor)
        self.client.get(self.product.get_absolute_url())
        self.assertEqual(product_metrics(self.product)["unique_visitors"], 2)

    def test_category_index_only_counts_public_listings(self):
        Product.objects.create(name="Unpublished", creator=self.creator, category=self.category)
        Product.objects.create(
            name="Hidden by moderation", creator=self.creator, category=self.category,
            state=Product.State.PUBLISHED, is_hidden=True,
        )
        response = self.client.get(reverse("products:categories"))
        self.assertContains(response, self.category.get_absolute_url())
        self.assertEqual(response.context["categories"].get(pk=self.category.pk).public_count, 1)
        self.assertNotContains(self.client.get(self.category.get_absolute_url()), "Unpublished")

    def test_actions_are_idempotent_and_followers_receive_product_updates(self):
        self.client.force_login(self.visitor)
        follow_url = reverse("products:action", args=[self.product.slug, "follow"])
        for _ in range(2):
            self.assertEqual(self.client.post(follow_url, {"selected": "1"}).status_code, 302)
        self.assertEqual(ProductActivity.objects.filter(product=self.product, kind="follow").count(), 1)
        self.client.post(reverse("products:action", args=[self.product.slug, "test"]), {"selected": "1"})
        self.assertEqual(product_metrics(self.product)["testers"], 1)
        self.client.force_login(self.creator)
        self.assertEqual(self.client.post(follow_url, {"selected": "1"}).status_code, 403)
        update_url = reverse("products:update_create", args=[self.product.slug])
        self.assertEqual(self.client.post(update_url, {"title": "Test release", "body": "New add-item field."}).status_code, 302)
        self.assertTrue(Notification.objects.filter(user=self.visitor, url__contains="tab=updates").exists())
        self.assertContains(self.client.get(self.product.get_absolute_url(), {"tab": "updates"}), "Test release")
        self.client.force_login(self.visitor)
        self.client.post(follow_url, {"selected": "0"})
        self.assertFalse(ProductActivity.objects.filter(product=self.product, kind="follow").exists())

    def test_upload_validated_private_until_published_and_deleted_after_commit(self):
        self.client.force_login(self.creator)
        create = reverse("products:create")
        fields = {"name": "Private upload", "status": "idea", "availability": "upcoming", "intent": "save"}
        self.assertContains(
            self.client.post(create, {**fields, "cover": SimpleUploadedFile("bad.png", b"<script>bad</script>")}),
            "Upload a valid image",
        )
        self.assertFalse(Product.objects.filter(name="Private upload").exists())
        data = BytesIO()
        Image.new("RGB", (16, 16), "#40a0b0").save(data, "PNG")
        cover = SimpleUploadedFile("sample.png", data.getvalue(), content_type="text/html")
        with TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp, PRODUCT_MEDIA_ROOT=tmp):
            self.assertEqual(self.client.post(create, {**fields, "cover": cover}).status_code, 302)
            draft = Product.objects.get(name="Private upload")
            image = ProductMedia.objects.get(product=draft)
            path = Path(image.image.path)
            self.assertEqual(path.suffix, ".png")
            owner_response = self.client.get(image.get_absolute_url())
            self.assertEqual(owner_response["Content-Type"], "image/png")
            owner_response.close()
            self.client.force_login(self.visitor)
            self.assertEqual(self.client.get(image.get_absolute_url()).status_code, 404)
            self.client.force_login(self.creator)
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.client.post(reverse("products:delete", args=[draft.slug])).status_code, 302)
            self.assertFalse(path.exists())
