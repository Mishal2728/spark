from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.validators import URLValidator
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone
from django.utils.deconstruct import deconstructible
from django.utils.text import slugify

WEB_URL = URLValidator(schemes=["http", "https"])


@deconstructible
class ProductMediaStorage(FileSystemStorage):
    @property
    def base_location(self):
        return settings.PRODUCT_MEDIA_ROOT


def image_path(instance, filename):
    return f"products/{instance.product_id}/{uuid4().hex}{Path(filename).suffix.lower()}"


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("products:category", args=[self.slug])

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:80] or f"category-{uuid4().hex[:10]}"
        super().save(*args, **kwargs)


class ProductQuerySet(models.QuerySet):
    def public(self):
        return self.filter(state=Product.State.PUBLISHED, is_hidden=False, creator__is_active=True)


class Product(models.Model):
    class Stage(models.TextChoices):
        IDEA = "idea", "Idea"
        PROTOTYPE = "prototype", "Prototype"
        DEVELOPMENT = "development", "Under development"
        ALPHA = "alpha", "Alpha"
        BETA = "beta", "Beta"
        LAUNCHED = "launched", "Launched"
        COMPLETED = "completed", "Completed"
        DISCONTINUED = "discontinued", "Discontinued"

    class State(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    class Availability(models.TextChoices):
        OPEN = "open", "Available"
        INVITE_ONLY = "invite", "By invitation"
        UPCOMING = "upcoming", "Coming soon"
        UNAVAILABLE = "unavailable", "Unavailable"

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=145, unique=True, editable=False)
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="products")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products", null=True, blank=True)
    summary = models.CharField("Short description", max_length=280, blank=True)
    description = models.TextField("Detailed description", max_length=6000, blank=True)
    problem = models.TextField("Problem being solved", max_length=3500, blank=True)
    solution = models.TextField("Proposed solution", max_length=3500, blank=True)
    audience = models.CharField("Who is it for?", max_length=350, blank=True)
    features = models.TextField("Key features", max_length=3000, blank=True, help_text="Use one line per feature.")
    tags = models.CharField(max_length=220, blank=True, help_text="Separate tags with commas.")
    status = models.CharField("Development stage", max_length=20, choices=Stage, default=Stage.IDEA)
    state = models.CharField("Listing visibility", max_length=10, choices=State, default=State.DRAFT, db_index=True)
    is_hidden = models.BooleanField("Hidden by moderation", default=False, db_index=True)
    availability = models.CharField(max_length=15, choices=Availability, default=Availability.UPCOMING)
    website = models.URLField("Product website", max_length=500, blank=True, validators=[WEB_URL])
    access_url = models.URLField("Try or download link", max_length=500, blank=True, validators=[WEB_URL])
    demo_url = models.URLField("Demo link", max_length=500, blank=True, validators=[WEB_URL])
    feedback_request = models.TextField("What feedback would help?", max_length=1000, blank=True)
    seeking_feedback = models.BooleanField("Seeking feedback", default=True)
    seeking_testers = models.BooleanField("Looking for testers", default=False)
    open_source = models.BooleanField("Open source", default=False)
    seeking_collaborators = models.BooleanField("Looking for collaborators", default=False)
    open_to_partnership = models.BooleanField("Open to business partners", default=False)
    open_to_purchase = models.BooleanField("Open to acquisition inquiries", default=False)
    open_to_license = models.BooleanField("Open to licensing inquiries", default=False)
    open_to_asset_sale = models.BooleanField("Open to selling assets or ownership rights", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    launched_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["-published_at", "-pk"]
        indexes = [models.Index(fields=["creator", "state"])]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = f"{slugify(self.name)[:105] or 'product'}-{uuid4().hex[:12]}"
        if self.state == self.State.PUBLISHED:
            now = timezone.now()
            fields = []
            if self.published_at is None:
                self.published_at = now
                fields.append("published_at")
            if self.status == self.Stage.LAUNCHED and self.launched_at is None:
                self.launched_at = now
                fields.append("launched_at")
            if fields and kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = [*kwargs["update_fields"], *fields]
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("products:detail", args=[self.slug])

    @property
    def tag_list(self):
        return [tag.strip() for tag in self.tags.split(",") if tag.strip()]

    @property
    def brand_media(self):
        images = list(self.media.all())
        return next((image for image in images if image.kind == ProductMedia.Kind.LOGO), None) or next(
            (image for image in images if image.kind == ProductMedia.Kind.COVER), None
        )

    @property
    def feature_list(self):
        return [line.strip() for line in self.features.splitlines() if line.strip()]

    @property
    def try_url(self):
        if self.availability == self.Availability.OPEN:
            return self.access_url or self.website
        return ""

    def available_for(self, kind):
        return {
            "general": True,
            "collaboration": self.seeking_collaborators,
            "purchase": self.open_to_purchase,
            "license": self.open_to_license,
            "ownership": self.open_to_asset_sale,
            "partnership": self.open_to_partnership,
        }.get(kind, False)


class ProductMedia(models.Model):
    class Kind(models.TextChoices):
        LOGO = "logo", "Logo"
        COVER = "cover", "Cover"
        SCREENSHOT = "screenshot", "Screenshot"

    product = models.ForeignKey(Product, related_name="media", on_delete=models.CASCADE)
    kind = models.CharField(max_length=12, choices=Kind)
    image = models.ImageField(upload_to=image_path, storage=ProductMediaStorage())
    content_type = models.CharField(max_length=20, editable=False)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "kind"], condition=models.Q(kind__in=["logo", "cover"]), name="one_product_logo_and_cover"
            )
        ]

    def get_absolute_url(self):
        return reverse("products:media", args=[self.pk])


@receiver(post_delete, sender=ProductMedia)
def clean_up_media(sender, instance, **kwargs):
    if instance.image:
        storage, name = instance.image.storage, instance.image.name
        transaction.on_commit(lambda: storage.delete(name), using=kwargs.get("using"))


class ProductActivity(models.Model):
    class Kind(models.TextChoices):
        LIKE = "like", "Like"
        SAVE = "save", "Save"
        FOLLOW = "follow", "Follow"
        INTEREST = "interest", "Express interest"
        TEST = "test", "I tried this product"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="product_activities")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="activities")
    kind = models.CharField(max_length=10, choices=Kind)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "product", "kind"], name="unique_product_activity")
        ]
        indexes = [models.Index(fields=["product", "kind", "created_at"])]


class ProductVisitor(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="visitors")
    identifier = models.CharField(max_length=64)
    views = models.PositiveIntegerField(default=0)
    last_viewed_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["product", "identifier"], name="unique_product_visitor")
        ]


class ProductUpdate(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="updates")
    title = models.CharField(max_length=150)
    body = models.TextField(max_length=5000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.title
