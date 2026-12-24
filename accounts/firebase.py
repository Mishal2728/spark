"""Server-side Firebase email/password client. Never accept a UID from a browser."""
import base64
import hashlib
import re
import secrets

import requests
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils.deprecation import MiddlewareMixin
from django.http import HttpResponse, JsonResponse
from django.views.decorators.debug import sensitive_variables

from .models import FirebaseIdentity

User = get_user_model()


class FirebaseError(Exception):
    pass


class InvalidCredentials(FirebaseError):
    pass


@sensitive_variables()
def request(method, service, path, *, token=None, payload=None, allow_missing=False):
    config = settings.FIREBASE_CONFIG
    if not config:
        raise FirebaseError("Firebase is not configured.")
    base = "https://" + service
    if settings.FIREBASE_EMULATORS:
        base = ("http://127.0.0.1:9099/" + service if service != "firestore.googleapis.com"
                else "http://127.0.0.1:8080")
    headers = {"X-Firebase-GMPID": config["appId"]}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        response = requests.request(method, base + path, headers=headers, json=payload,
                                    params={"key": config["apiKey"]}, timeout=(4, 10), allow_redirects=False)
        if response.status_code == 404 and allow_missing:
            return None
        result = response.json()
        if response.status_code == 200:
            return result
        code = result.get("error", {}).get("message", "").split(" : ")[0]
        if code in {"INVALID_LOGIN_CREDENTIALS", "INVALID_PASSWORD", "EMAIL_NOT_FOUND", "USER_DISABLED", "INVALID_EMAIL"}:
            raise InvalidCredentials("Check your email and password.")
        if code == "EMAIL_EXISTS":
            raise FirebaseError("Could not create this account. Try signing in.")
        if code in {"PASSWORD_DOES_NOT_MEET_REQUIREMENTS", "WEAK_PASSWORD"}:
            raise FirebaseError("Choose a stronger password.")
    except (requests.RequestException, ValueError):
        pass
    raise FirebaseError("Could not reach your account. Please try again.")


@sensitive_variables()
def auth(action, **payload):
    return request("POST", "identitytoolkit.googleapis.com", "/v1/accounts:" + action, payload=payload)


@sensitive_variables()
def credentials(email, password, *, create=False):
    data = auth("signUp" if create else "signInWithPassword", email=email.strip(),
                password=password, returnSecureToken=True)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", data.get("localId", "")) or not data.get("idToken"):
        raise FirebaseError("Invalid account response.")
    return data


@sensitive_variables()
def reauthenticate(user, password):
    result = credentials(user.email, password)
    if result["localId"] != user.firebase_identity.uid:
        raise InvalidCredentials("Check your password.")
    return result["idToken"]


def cipher(uid):
    key = hashlib.pbkdf2_hmac("sha256", settings.SECRET_KEY.encode(), ("spark:firebase:" + uid).encode(), 100000)
    return Fernet(base64.urlsafe_b64encode(key))


@sensitive_variables()
def remember(identity, data):
    identity.encrypted_refresh = cipher(identity.uid).encrypt(data["refreshToken"].encode()).decode()
    identity.save()


@sensitive_variables()
def access_token(identity):
    try:
        refresh = cipher(identity.uid).decrypt(identity.encrypted_refresh.encode()).decode()
    except InvalidToken:
        raise FirebaseError("Please sign in again.") from None
    data = request("POST", "securetoken.googleapis.com", "/v1/token",
                   payload={"grant_type": "refresh_token", "refresh_token": refresh})
    if data.get("user_id") != identity.uid:
        raise FirebaseError("Please sign in again.")
    if data.get("refresh_token") and data["refresh_token"] != refresh:
        remember(identity, {"refreshToken": data["refresh_token"]})
    return data["id_token"]


def document(identity, token, method, payload=None):
    project = settings.FIREBASE_CONFIG["projectId"]
    path = f"/v1/projects/{project}/databases/(default)/documents/sparkProfiles/{identity.uid}"
    return request(method, "firestore.googleapis.com", path, token=token,
                   payload=payload, allow_missing=method in ("GET", "DELETE"))


def push(profile, token=None):
    identity = getattr(profile.user, "firebase_identity", None)
    if not identity:
        return
    document(identity, token or access_token(identity), "PATCH", {"fields": {
        "displayName": {"stringValue": profile.display_name},
        "bio": {"stringValue": profile.bio},
        "appearance": {"stringValue": profile.appearance},
        "onboarded": {"booleanValue": profile.public_onboarded},
    }})


def pull(user, token):
    data = document(user.firebase_identity, token, "GET")
    if data is None:
        push(user.profile, token)
        return
    fields = data["fields"]
    profile = user.profile
    profile.display_name = fields["displayName"]["stringValue"]
    profile.bio = fields["bio"]["stringValue"]
    profile.appearance = fields["appearance"]["stringValue"]
    profile.public_onboarded = fields["onboarded"]["booleanValue"]
    type(profile).objects.filter(pk=profile.pk).update(
        display_name=profile.display_name, bio=profile.bio, appearance=profile.appearance,
        public_onboarded=profile.public_onboarded)


@sensitive_variables()
def register(user, password):
    user.set_unusable_password()
    user.save()
    data = credentials(user.email, password, create=True)
    identity = FirebaseIdentity(user=user, uid=data["localId"])
    try:
        remember(identity, data)
        push(user.profile, data["idToken"])
    except FirebaseError:
        # Only compensate the identity returned by this sign-up operation.
        auth("delete", idToken=data["idToken"])
        raise
    return user


@sensitive_variables()
def sign_in(email, password):
    data = credentials(email, password)
    with transaction.atomic():
        identity = FirebaseIdentity.objects.select_related("user").filter(uid=data["localId"]).first()
        if identity is None:
            # Accounts created outside Spark get a fresh handle, never an existing account.
            user = User.objects.create_user("member-" + secrets.token_hex(6), email=data["email"])
            identity = FirebaseIdentity(user=user, uid=data["localId"])
        user = identity.user
        if not user.is_active:
            raise InvalidCredentials("Check your email and password.")
        if user.email != data["email"]:
            user.email = data["email"]
            user.save(update_fields=["email"])
        remember(identity, data)
        pull(user, data["idToken"])
    return user


@sensitive_variables()
def change_password(user, token, password):
    data = auth("update", idToken=token, password=password, returnSecureToken=True)
    remember(user.firebase_identity, data)
    user.set_unusable_password()
    user.save(update_fields=["password"])
    return user


def delete(user, token):
    document(user.firebase_identity, token, "DELETE")
    auth("delete", idToken=token)


class FirebaseErrors(MiddlewareMixin):
    def process_exception(self, request, exception):
        if isinstance(exception, FirebaseError):
            if request.path.startswith("/api/"):
                return JsonResponse({"error": {"code": "firebase_unavailable", "message": str(exception)}}, status=503)
            return HttpResponse(str(exception), status=503, content_type="text/plain")
