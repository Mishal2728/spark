from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from community.models import Conversation, Message
from products.models import Category, Product

from .models import AccountSession, Block, CreatorFollow, Report

User = get_user_model()
PASSWORD = "An-unusual-4-test-password"
NEW_PASSWORD = "A-different-8-test-password"


class AccountFlows(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("tester", password=PASSWORD)
        self.creator = User.objects.create_user("maker", password=PASSWORD)
        self.creator.profile.is_creator = True
        self.creator.profile.save(update_fields=["is_creator"])
        self.category = Category.objects.first()

    @override_settings(FIREBASE_CONFIG={"projectId": "demo-spark"})
    def test_taken_username_shows_field_error_before_firebase_signup(self):
        from unittest.mock import patch

        with patch("accounts.firebase.register") as register:
            for name in ("tester", "TeStEr"):
                with self.subTest(name=name):
                    response = self.client.post(reverse("register"), {
                        "username": name, "email": "new@example.com",
                        "password1": PASSWORD, "password2": PASSWORD,
                    })
                    self.assertEqual(response.status_code, 200)
                    self.assertFormError(response.context["form"], "username",
                                         "This username is taken. Choose another or sign in.")
                    self.assertContains(response, reverse("login"))
            register.assert_not_called()

    def test_guest_browsing_registration_onboarding_and_mode_switch(self):
        self.assertContains(self.client.get(reverse("home")), "Find a product to try")
        self.assertEqual(self.client.get(reverse("products:discover")).status_code, 200)
        target = reverse("community:problem_create")
        response = self.client.post(reverse("register"), {
            "username": "NewBuilder", "password1": PASSWORD, "password2": PASSWORD, "next": target,
        })
        self.assertRedirects(response, reverse("welcome"))
        member = User.objects.get(username="newbuilder")
        self.assertTrue(member.check_password(PASSWORD))
        self.assertNotEqual(member.password, PASSWORD)
        self.assertRedirects(self.client.post(reverse("welcome"), {"interests": [self.category.pk]}), target)
        member.profile.refresh_from_db()
        self.assertTrue(member.profile.public_onboarded)
        self.assertTrue(member.profile.interests.filter(pk=self.category.pk).exists())
        self.assertRedirects(self.client.post(reverse("switch_mode", args=["creator"])), reverse("creator_setup"))
        response = self.client.post(reverse("creator_setup"), {
            "display_name": "Independent Maker", "bio": "Builds simple prototypes.",
        })
        self.assertRedirects(response, reverse("creator_dashboard"))
        self.assertEqual(self.client.session["mode"], "creator")
        self.assertRedirects(self.client.post(reverse("switch_mode", args=["public"])), reverse("dashboard"))
        self.assertEqual(self.client.session["mode"], "public")
        self.assertRedirects(self.client.post(reverse("logout")), reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_password_change_revokes_other_sessions_and_preserves_current(self):
        first = self.client
        second = Client()
        self.assertTrue(first.login(username=self.user.username, password=PASSWORD))
        self.assertTrue(second.login(username=self.user.username, password=PASSWORD))
        old_keys = set(AccountSession.objects.filter(user=self.user).values_list("session_key", flat=True))
        self.assertEqual(len(old_keys), 2)
        result = first.post(reverse("change_password"), {
            "old_password": PASSWORD, "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD,
        })
        self.assertRedirects(result, reverse("sessions"))
        self.assertEqual(AccountSession.objects.filter(user=self.user).count(), 1)
        self.assertFalse(Session.objects.filter(session_key__in=old_keys).exists())
        self.assertEqual(first.get(reverse("dashboard")).status_code, 200)
        self.assertEqual(second.get(reverse("dashboard")).status_code, 302)
        self.assertFalse(second.login(username=self.user.username, password=PASSWORD))
        self.assertTrue(second.login(username=self.user.username, password=NEW_PASSWORD))

    def test_account_settings_blocking_and_creator_follow(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("settings"), {
            "username": "updated-tester", "display_name": "Test participant", "bio": "Tries new products.",
        })
        self.assertRedirects(response, reverse("settings"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "updated-tester")
        self.assertEqual(self.user.profile.name, "Test participant")
        self.client.post(reverse("appearance"), {"appearance": "dark"})
        self.assertContains(self.client.get(reverse("home")), 'data-appearance="dark"')
        self.client.post(reverse("follow_creator", args=[self.creator.username]), {"intent": "add"})
        self.assertContains(self.client.get(reverse("library") + "?tab=creators"), self.creator.username)
        self.client.post(reverse("block_user", args=[self.creator.username]), {"intent": "add"})
        self.assertTrue(Block.objects.filter(blocker=self.user, blocked=self.creator).exists())
        self.assertFalse(CreatorFollow.objects.filter(follower=self.user, creator=self.creator).exists())
        self.assertEqual(self.client.post(reverse("follow_creator", args=[self.creator.username])).status_code, 403)
        self.client.post(reverse("block_user", args=[self.creator.username]), {"intent": "remove"})
        self.assertFalse(Block.objects.filter(blocker=self.user, blocked=self.creator).exists())

    def test_account_deletion_removes_session_and_content(self):
        self.client.force_login(self.creator)
        product = Product.objects.create(name="Private draft", creator=self.creator)
        response = self.client.post(reverse("delete_account"), {"password": PASSWORD, "confirm": "on"})
        self.assertRedirects(response, reverse("home"))
        self.assertFalse(User.objects.filter(pk=self.creator.pk).exists())
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_reports_are_unique_and_queue_is_staff_only(self):
        self.client.force_login(self.user)
        product = Product.objects.create(
            name="Public listing", creator=self.creator, category=self.category,
            state=Product.State.PUBLISHED,
        )
        url = reverse("report", args=["product", product.pk])
        for _ in range(2):
            self.assertEqual(self.client.post(url, {"reason": "spam"}).status_code, 302)
        self.assertEqual(Report.objects.filter(reporter=self.user, object_id=product.pk).count(), 1)
        self.assertEqual(self.client.get(reverse("moderation")).status_code, 302)
        basic_staff = User.objects.create_user("staff", is_staff=True)
        self.client.force_login(basic_staff)
        self.assertEqual(self.client.get(reverse("moderation")).status_code, 403)
        administrator = User.objects.create_superuser("administrator")
        self.client.force_login(administrator)
        self.assertContains(self.client.get(reverse("moderation")), "Product #")
        report = Report.objects.get()
        self.assertEqual(self.client.post(reverse("admin:accounts_report_changelist"), {
            "action": "hide_reported_content", "_selected_action": [report.pk], "index": "0",
        }).status_code, 302)
        product.refresh_from_db()
        report.refresh_from_db()
        self.assertTrue(product.is_hidden)
        self.assertEqual(report.status, Report.Status.RESOLVED)
        self.assertFalse(Product.objects.public().filter(pk=product.pk).exists())

    def test_private_message_cannot_be_reported_by_nonparticipant(self):
        other = User.objects.create_user("other")
        conversation = Conversation.objects.create(participant_low=self.user, participant_high=self.creator)
        message = Message.objects.create(conversation=conversation, sender=self.creator, body="Private context.")
        self.client.force_login(other)
        self.assertEqual(self.client.post(reverse("report", args=["message", message.pk]), {"reason": "spam"}).status_code, 404)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(reverse("report", args=["message", message.pk]), {"reason": "abuse"}).status_code, 302)

    def test_rate_limit_and_safe_signup_return(self):
        external = "https://example.invalid/"
        self.client.post(reverse("register"), {
            "username": "normal-user", "password1": PASSWORD, "password2": PASSWORD, "next": external,
        })
        self.assertRedirects(self.client.post(reverse("welcome"), {"skip": "1"}), reverse("products:discover"))
        self.client.post(reverse("logout"))
        for _ in range(12):
            result = self.client.post(reverse("login"), {"username": "tester", "password": "incorrect"})
            self.assertEqual(result.status_code, 200)
        self.assertEqual(self.client.post(reverse("login"), {"username": "tester", "password": "incorrect"}).status_code, 429)


class ThemeTests(TestCase):
    def test_guest_preference_is_optional_and_persistent(self):
        self.assertContains(self.client.get('/'), 'data-appearance="light"')
        change = reverse("set_theme")
        self.assertEqual(self.client.get(change).status_code, 405)
        self.assertEqual(self.client.post(change, {"appearance": "invalid"}).status_code, 400)
        res = self.client.post(change, {"appearance":"dark", "next":"//example.org"})
        self.assertRedirects(res, "/")
        self.assertContains(self.client.get(reverse("products:discover")), 'data-appearance="dark"')
        self.client.post(change, {"appearance": "light"})
        self.assertContains(self.client.get('/'), 'data-appearance="light"')

    def test_member_preference_follows_account(self):
        member = User.objects.create_user("theme_member")
        self.assertEqual(member.profile.appearance, "light")
        self.client.force_login(member)
        response = self.client.post(reverse("set_theme"), {"appearance":"dark"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(response.status_code, 204)
        member.profile.refresh_from_db()
        self.assertEqual(member.profile.appearance, "dark")
        self.assertContains(self.client.get(reverse("appearance")), 'data-appearance="dark"')
