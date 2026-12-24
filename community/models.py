from django.conf import settings
from django.db import models
from django.db.models import Count, F, Q
from django.urls import reverse
from django.utils import timezone


class ProblemQuerySet(models.QuerySet):
    def public(self):
        return self.filter(is_hidden=False, archived_at__isnull=True, owner__is_active=True)

    def with_reaction_counts(self):
        return self.annotate(
            support_count=Count(
                "reactions", filter=Q(reactions__kind=ProblemReaction.Kind.SUPPORT), distinct=True,
            ),
            same_count=Count(
                "reactions", filter=Q(reactions__kind=ProblemReaction.Kind.SAME), distinct=True,
            ),
            interest_count=Count(
                "reactions", filter=Q(reactions__kind=ProblemReaction.Kind.INTEREST), distinct=True,
            ),
            solving_count=Count(
                "reactions", filter=Q(reactions__kind=ProblemReaction.Kind.SOLVING), distinct=True,
            ),
        )


class Problem(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="problems")
    title = models.CharField(max_length=120)
    description = models.TextField()
    why = models.TextField(blank=True)
    affected_people = models.TextField(blank=True)
    limitations = models.TextField(blank=True)
    expected_features = models.TextField(blank=True)
    desired_outcome = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    is_hidden = models.BooleanField(default=False)

    objects = ProblemQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at", "-pk")

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("community:problem_detail", args=[self.pk])


class ProblemReaction(models.Model):
    class Kind(models.TextChoices):
        SUPPORT = "support", "Support"
        SAME = "same", "I have this problem"
        INTEREST = "interest", "Interested in a solution"
        SOLVING = "solving", "I want to solve this"

    problem = models.ForeignKey(Problem, on_delete=models.CASCADE, related_name="reactions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="problem_reactions")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("problem", "user", "kind"), name="community_unique_problem_reaction"),
        ]


class Proposal(models.Model):
    class Kind(models.TextChoices):
        SOLUTION = "solution", "Solution proposal"
        PROGRESS = "progress", "Progress update"
        INVITATION = "invitation", "Testing invitation"

    problem = models.ForeignKey(Problem, on_delete=models.CASCADE, related_name="proposals")
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="problem_proposals")
    product = models.ForeignKey(
        "products.Product", blank=True, null=True, on_delete=models.SET_NULL, related_name="problem_proposals",
    )
    kind = models.CharField(max_length=12, choices=Kind.choices)
    title = models.CharField(max_length=120)
    body = models.TextField()
    is_hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")

    def __str__(self):
        return self.title


class ProblemComment(models.Model):
    MAX_DEPTH = 3

    problem = models.ForeignKey(Problem, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="problem_comments")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="replies")
    body = models.TextField()
    is_hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")
        indexes = [models.Index(fields=("problem", "parent", "created_at"))]

    def __str__(self):
        return self.body[:80]


class ConversationQuerySet(models.QuerySet):
    def for_user(self, user):
        return self.filter(Q(participant_low=user) | Q(participant_high=user))


class Conversation(models.Model):
    class Kind(models.TextChoices):
        GENERAL = "general", "General message"
        COLLABORATION = "collaboration", "Collaboration"
        PURCHASE = "purchase", "Acquisition"
        LICENSE = "license", "Licensing"
        OWNERSHIP = "ownership", "Assets and ownership"
        PARTNERSHIP = "partnership", "Partnership"

    participant_low = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations_low",
    )
    participant_high = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations_high",
    )
    product = models.ForeignKey(
        "products.Product", blank=True, null=True, on_delete=models.SET_NULL, related_name="inquiries",
    )
    # Keep thread identity and context when a listing is deleted.
    product_key = models.PositiveBigIntegerField(default=0, editable=False)
    product_name = models.CharField(max_length=200, blank=True)
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.GENERAL)
    last_message_at = models.DateTimeField(default=timezone.now, db_index=True)

    objects = ConversationQuerySet.as_manager()

    class Meta:
        ordering = ("-last_message_at", "-pk")
        constraints = [
            models.CheckConstraint(condition=Q(participant_low__lt=F("participant_high")), name="community_ordered_pair"),
            models.UniqueConstraint(
                fields=("participant_low", "participant_high", "kind", "product_key"),
                name="community_unique_conversation",
            ),
        ]

    def __str__(self):
        return self.subject

    @property
    def subject(self):
        if not self.product_name:
            return "Direct message"
        topic = "Product question" if self.kind == self.Kind.GENERAL else self.get_kind_display()
        return f"{self.product_name} · {topic}"

    def other_participant(self, user):
        if self.participant_low_id == user.pk:
            return self.participant_high
        if self.participant_high_id == user.pk:
            return self.participant_low
        raise ValueError("Only participants can view their conversation.")

    def get_absolute_url(self):
        return reverse("community:conversation", args=[self.pk])


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="entries")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_community_messages")
    body = models.TextField()
    is_hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")
        indexes = [models.Index(fields=("conversation", "created_at"))]

    def __str__(self):
        return f"Message {self.pk}"


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="spark_notifications")
    text = models.CharField(max_length=255)
    url = models.CharField(max_length=360, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [models.Index(fields=("user", "read_at", "created_at"))]

    def __str__(self):
        return self.text
