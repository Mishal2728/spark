from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models


class Profile(models.Model):
    class Appearance(models.TextChoices):
        SYSTEM = "system", "Match device"
        LIGHT = "light", "Light"
        DARK = "dark", "Dark"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    display_name = models.CharField(max_length=80, blank=True)
    bio = models.CharField(max_length=600, blank=True)
    is_creator = models.BooleanField(default=False)
    public_onboarded = models.BooleanField(default=False)
    interests = models.ManyToManyField("products.Category", blank=True, related_name="interested_profiles")
    appearance = models.CharField(max_length=6, choices=Appearance.choices, default=Appearance.LIGHT)

    @property
    def name(self):
        return self.display_name or self.user.username

    def __str__(self):
        return self.name


class CreatorFollow(models.Model):
    follower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="creator_follows")
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="creator_followers")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["follower", "creator"], name="one_follow_per_creator"),
            models.CheckConstraint(condition=~models.Q(follower=models.F("creator")), name="creator_cannot_follow_self"),
        ]


class Block(models.Model):
    blocker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks")
    blocked = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocked_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["blocker", "blocked"], name="one_block_per_user"),
            models.CheckConstraint(condition=~models.Q(blocker=models.F("blocked")), name="user_cannot_block_self"),
        ]


class AccountSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="account_sessions")
    session_key = models.CharField(max_length=40, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Report(models.Model):
    class Kind(models.TextChoices):
        PRODUCT = "product", "Product"
        USER = "user", "User"
        REVIEW = "review", "Review"
        COMMENT = "comment", "Reply"
        SUGGESTION = "suggestion", "Suggestion"
        DISCUSSION = "discussion", "Discussion"
        FEEDBACK = "feedback", "Feedback"
        PROBLEM = "problem", "Problem"
        PROPOSAL = "proposal", "Solution or progress update"
        PROBLEM_COMMENT = "problem-comment", "Problem comment"
        MESSAGE = "message", "Message"

    class Reason(models.TextChoices):
        SPAM = "spam", "Spam"
        ABUSE = "abuse", "Harassment or abuse"
        INAPPROPRIATE = "inappropriate", "Inappropriate content"
        OTHER = "other", "Something else"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        RESOLVED = "resolved", "Resolved"
        DISMISSED = "dismissed", "Dismissed"

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="submitted_reports"
    )
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    content_object = GenericForeignKey()
    kind = models.CharField(max_length=18, choices=Kind.choices)
    reason = models.CharField(max_length=18, choices=Reason.choices)
    detail = models.CharField(max_length=1500, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "content_type", "object_id"],
                condition=models.Q(status="open"),
                name="one_open_report_per_target",
            ),
        ]
        indexes = [models.Index(fields=["status", "-created_at"])]


class FirebaseIdentity(models.Model):
    # A local username or email is never proof of ownership of a Firebase UID.
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="firebase_identity")
    uid = models.CharField(max_length=128, unique=True, editable=False)
    encrypted_refresh = models.TextField(editable=False, blank=True)
