from django.conf import settings
from django.db import models


class AccessToken(models.Model):
    class Mode(models.TextChoices):
        PUBLIC = "public", "Public"
        CREATOR = "creator", "Creator"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="api_tokens")
    digest = models.CharField(max_length=64, unique=True, editable=False)
    auth_hash = models.CharField(max_length=64, editable=False)
    mode = models.CharField(max_length=7, choices=Mode, default=Mode.PUBLIC)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
