"""Run against the demo emulators only. Never create test users in the real project."""
import secrets
from unittest import skipUnless

from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from . import firebase


@skipUnless(settings.FIREBASE_EMULATORS, "requires demo-spark emulators")
class FirebaseTests(TestCase):
    def setUp(self):
        self.email = f"{secrets.token_hex(10)}@example.com"
        self.password = secrets.token_urlsafe(22)
        response = self.client.post(reverse("register"), {
            "email": self.email, "username": "tester", "password1": self.password, "password2": self.password,
        })
        self.assertEqual(response.status_code, 302, response.context and response.context["form"].errors)
        self.user = User.objects.get(username="tester")
        self.assertFalse(self.user.has_usable_password())

    def test_web_lifecycle(self):
        identity = self.user.firebase_identity
        self.assertEqual(self.client.post("/welcome/", {"skip":"1"}).status_code, 302)
        self.assertEqual(self.client.post("/theme/", {"appearance":"dark"}).status_code, 302)
        token = firebase.access_token(identity)
        fields = firebase.document(identity, token, "GET")["fields"]
        self.assertEqual(fields["appearance"]["stringValue"], "dark")
        self.assertTrue(fields["onboarded"]["booleanValue"])
        new = secrets.token_urlsafe(22)
        response = self.client.post(reverse("change_password"), {
            "old_password": self.password, "new_password1": new, "new_password2": new})
        self.assertEqual(response.status_code, 302)
        self.client.logout()
        self.assertEqual(self.client.post("/sign-in/", {"email": self.email, "password": self.password}).status_code, 200)
        self.assertEqual(self.client.post("/sign-in/", {"email": self.email, "password": new}).status_code, 302)
        self.assertEqual(self.client.post(reverse("delete_account"), {"password": new, "confirm":"on"}).status_code, 302)
        self.assertFalse(User.objects.filter(username="tester").exists())
        with self.assertRaises(firebase.InvalidCredentials):
            firebase.credentials(self.email, new)

    def test_api_and_rules(self):
        response = self.client.post(reverse("api:login"), {"email": self.email, "password": self.password}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        identity = self.user.firebase_identity
        other = firebase.credentials("other-" + self.email, self.password, create=True)
        for method in ["GET", "DELETE", "PATCH"]:
            with self.assertRaises(firebase.FirebaseError):
                firebase.document(identity, other["idToken"], method)
        token = firebase.access_token(identity)
        profile = firebase.document(identity, token, "GET")
        with self.assertRaises(firebase.FirebaseError):
            firebase.document(identity, None, "GET")
        for key, value in [("admin", {"booleanValue":True}), ("bio", {"stringValue":"x"*601}),
                           ("appearance",{"stringValue":"unknown"}), ("onboarded",{"stringValue":"yes"})]:
            with self.assertRaises(firebase.FirebaseError):
                firebase.document(identity, token, "PATCH", {"fields":{**profile["fields"], key:value}})
