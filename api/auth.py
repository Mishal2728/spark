import hashlib
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from .models import AccessToken

_TOKEN_PATTERN = re.compile(r"spk_[A-Za-z0-9_-]{43}\Z")


def token_digest(secret):
    return hashlib.sha256(secret.encode("ascii")).hexdigest()


def issue_token(user):
    """Return the secret once. Persist only its digest and the account's current auth hash."""
    raw_secret = f"spk_{secrets.token_urlsafe(32)}"
    lifetime = timedelta(seconds=settings.SPARK_API_TOKEN_SECONDS)
    token = AccessToken.objects.create(
        user=user,
        digest=token_digest(raw_secret),
        auth_hash=user.get_session_auth_hash(),
        expires_at=timezone.now() + lifetime,
    )
    return raw_secret, token


def bearer_token(authorization):
    scheme, separator, secret = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not _TOKEN_PATTERN.fullmatch(secret):
        return None
    token = (
        AccessToken.objects.select_related("user", "user__profile")
        .filter(digest=token_digest(secret), expires_at__gt=timezone.now(), user__is_active=True)
        .first()
    )
    if token is None or not constant_time_compare(token.auth_hash, token.user.get_session_auth_hash()):
        return None
    return token
