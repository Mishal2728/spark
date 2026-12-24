from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CreatorFollow, Report
from products.models import Category, Product

from .auth import issue_token, token_digest
from .models import AccessToken

PASSWORD = "Local-test-password-404"
NEW_PASSWORD = "New-local-password-605"
User = get_user_model()


def authorization(token):
    return {"Authorization": f"Bearer {token}"}


class AccountApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client(enforce_csrf_checks=True)

    def test_register_token_lifecycle_and_browser_cookie_boundary(self):
        response = self.client.post(
            reverse("api:register"),
            {"username": "new-participant", "password": PASSWORD},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        account = response.json()["data"]
        secret = account["access_token"]
        token = AccessToken.objects.get()
        self.assertEqual(token.digest, token_digest(secret))
        self.assertNotIn(secret, token.digest)
        self.assertTrue(token.user.check_password(PASSWORD))
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertTrue(self.client.login(username="new-participant", password=PASSWORD))
        rejected = self.client.get(reverse("api:account"))
        self.assertEqual(rejected.status_code, 401)
        self.assertEqual(rejected.json()["error"]["code"], "unauthenticated")
        self.assertEqual(self.client.get(reverse("api:account"), headers=authorization(secret)).status_code, 200)
        self.assertEqual(self.client.post(reverse("api:logout"), headers=authorization(secret)).status_code, 200)
        self.assertEqual(self.client.get(reverse("api:account"), headers=authorization(secret)).status_code, 401)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_creator_mode_uses_the_same_profile_as_the_website(self):
        user = User.objects.create_user("test-maker", password=PASSWORD)
        secret, _ = issue_token(user)
        headers = authorization(secret)
        response = self.client.patch(reverse("api:mode"), {"mode": "creator"}, content_type="application/json", headers=headers)
        self.assertEqual(response.status_code, 403)
        response = self.client.post(
            reverse("api:creator"), {"display_name": "Test maker"}, content_type="application/json", headers=headers,
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["data"]["mode"], "creator")
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse("creator_dashboard")), "<span>My products</span>")
        category = Category.objects.first()
        preferences = self.client.patch(
            reverse("api:preferences"), {"appearance": "dark", "interests": [category.pk]},
            content_type="application/json", headers=headers,
        )
        self.assertEqual(preferences.status_code, 200)
        self.assertContains(self.client.get(reverse("home")), 'data-appearance="dark"')

    def test_password_change_rotates_token_and_revokes_old_sessions(self):
        user = User.objects.create_user("multi-session", password=PASSWORD)
        first, _ = issue_token(user)
        second, _ = issue_token(user)
        web = Client()
        web.force_login(user)
        response = self.client.post(
            reverse("api:change_password"),
            {"old_password": PASSWORD, "new_password": NEW_PASSWORD},
            content_type="application/json", headers=authorization(first),
        )
        self.assertEqual(response.status_code, 200, response.content)
        fresh = response.json()["data"]["access_token"]
        for old in (first, second):
            self.assertEqual(self.client.get(reverse("api:account"), headers=authorization(old)).status_code, 401)
        self.assertEqual(web.get(reverse("dashboard")).status_code, 302)
        self.assertEqual(self.client.get(reverse("api:account"), headers=authorization(fresh)).status_code, 200)
        AccessToken.objects.filter(user=user).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get(reverse("api:account"), headers=authorization(fresh)).status_code, 401)

    def test_follow_block_and_report_share_web_rules(self):
        member = User.objects.create_user("member")
        maker = User.objects.create_user("maker")
        maker.profile.is_creator = True
        maker.profile.save(update_fields=["is_creator"])
        product = Product.objects.create(name="Shared project", creator=maker, state=Product.State.PUBLISHED)
        token, _ = issue_token(member)
        headers = authorization(token)

        follow = reverse("api:profile-follow", args=[maker.username])
        block = reverse("api:profile-block", args=[maker.username])
        self.assertEqual(self.client.put(follow, headers=headers).status_code, 200)
        self.assertTrue(CreatorFollow.objects.filter(follower=member, creator=maker).exists())
        self.assertEqual(self.client.put(block, headers=headers).status_code, 200)
        self.assertFalse(CreatorFollow.objects.filter(follower=member, creator=maker).exists())
        self.assertEqual(self.client.put(follow, headers=headers).status_code, 403)

        target = reverse("api:report", args=["product", product.pk])
        for expected in (201, 200):
            response = self.client.post(target, {"reason": "spam"}, content_type="application/json", headers=headers)
            self.assertEqual(response.status_code, expected)
        self.assertEqual(Report.objects.filter(reporter=member).count(), 1)
