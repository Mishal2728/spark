from django.conf import settings
from django.db import models
from django.db.models import Q


class PublishedEntryQuerySet(models.QuerySet):
    def public(self):
        from products.models import Product

        return self.filter(is_visible=True, author__is_active=True, product__in=Product.objects.public())


class Feedback(models.Model):
    product = models.ForeignKey(
        "products.Product", on_delete=models.CASCADE, related_name="validation_feedback"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="product_feedback"
    )
    tried = models.BooleanField()
    test_context = models.CharField(max_length=300, blank=True)
    solves_problem = models.BooleanField(null=True)
    usefulness = models.PositiveSmallIntegerField()
    regular_use = models.BooleanField(null=True)
    recommend = models.BooleanField(null=True)
    clarity = models.PositiveSmallIntegerField()
    satisfaction = models.PositiveSmallIntegerField()
    completed_interest = models.BooleanField(null=True)
    purchase_interest = models.BooleanField(null=True)
    body = models.TextField(max_length=2500, blank=True)
    missing_features = models.TextField(max_length=1500, blank=True)
    issues = models.TextField(max_length=1500, blank=True)
    is_visible = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = PublishedEntryQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at", "-pk")
        constraints = [
            models.UniqueConstraint(fields=("product", "author"), name="one_product_feedback_per_author"),
            models.CheckConstraint(
                condition=Q(usefulness__range=(1, 5), clarity__range=(1, 5), satisfaction__range=(1, 5)),
                name="feedback_ratings_in_range",
            ),
        ]

    def __str__(self):
        return f"{self.author} on {self.product}"


class Contribution(models.Model):
    class Kind(models.TextChoices):
        REVIEW = "review", "Review"
        IMPROVEMENT = "suggestion", "Improvement suggestion"
        FEATURE = "feature", "Feature request"
        BUG = "bug", "Bug report"
        USABILITY = "ux", "Usability suggestion"
        DISCUSSION = "discussion", "Discussion"

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under review"
        ACCEPTED = "accepted", "Accepted"
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        IMPLEMENTED = "implemented", "Implemented"
        DECLINED = "declined", "Declined"

    SUGGESTION_KINDS = (Kind.IMPROVEMENT, Kind.FEATURE, Kind.BUG, Kind.USABILITY)

    product = models.ForeignKey(
        "products.Product", on_delete=models.CASCADE, related_name="contributions"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="contributions"
    )
    kind = models.CharField(max_length=12, choices=Kind)
    title = models.CharField(max_length=120)
    body = models.TextField(max_length=4000)
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=14, choices=Status, default=Status.SUBMITTED)
    is_visible = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = PublishedEntryQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [models.Index(fields=("product", "kind", "is_visible", "-created_at"))]
        constraints = [
            models.UniqueConstraint(
                fields=("product", "author"), condition=Q(kind="review"), name="one_review_per_author"
            ),
            models.CheckConstraint(
                condition=(
                    Q(kind="review", rating__isnull=False, rating__range=(1, 5))
                    | (~Q(kind="review") & Q(rating__isnull=True))
                ),
                name="rating_only_for_reviews",
            ),
        ]

    @property
    def is_suggestion(self):
        return self.kind in self.SUGGESTION_KINDS

    @property
    def report_kind(self):
        return "suggestion" if self.is_suggestion else self.kind

    def __str__(self):
        return self.title


class Reply(models.Model):
    contribution = models.ForeignKey(
        Contribution, on_delete=models.CASCADE, related_name="replies", null=True, blank=True
    )
    feedback = models.ForeignKey(
        Feedback, on_delete=models.CASCADE, related_name="replies", null=True, blank=True
    )
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, related_name="children", null=True, blank=True
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="contribution_replies"
    )
    body = models.TextField(max_length=2500)
    is_visible = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(contribution__isnull=False, feedback__isnull=True)
                    | Q(contribution__isnull=True, feedback__isnull=False)
                ),
                name="reply_has_exactly_one_thread",
            ),
        ]

    @property
    def product(self):
        return (self.contribution or self.feedback).product

    def __str__(self):
        return f"Reply by {self.author}"


class SuggestionVote(models.Model):
    contribution = models.ForeignKey(
        Contribution, on_delete=models.CASCADE, related_name="votes"
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("contribution", "user"), name="one_vote_per_suggestion")
        ]
