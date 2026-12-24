from contextlib import contextmanager
from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, F, IntegerField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import salted_hmac

from community.services import blocked_ids, is_blocked, notify

from .forms import MAX_SCREENSHOTS
from .models import Category, Product, ProductActivity, ProductMedia, ProductVisitor


COLLECTIONS = {
    "launched": "Recently launched",
    "feedback": "Seeking feedback",
    "testers": "Seeking testers",
    "development": "Under development",
    "ideas": "Ideas",
    "open-source": "Open source",
    "collaboration": "Open to collaboration",
    "acquisition": "Open to acquisition",
}
SORTS = {"latest": "Latest", "trending": "Trending", "popular": "Popular", "updated": "Recently updated"}
FILTERS = {
    "launched": Q(status=Product.Stage.LAUNCHED),
    "feedback": Q(seeking_feedback=True),
    "testers": Q(seeking_testers=True),
    "development": Q(status__in=[
        Product.Stage.PROTOTYPE, Product.Stage.DEVELOPMENT, Product.Stage.ALPHA, Product.Stage.BETA,
    ]),
    "ideas": Q(status=Product.Stage.IDEA),
    "open-source": Q(open_source=True),
    "collaboration": Q(seeking_collaborators=True) | Q(open_to_partnership=True),
    "acquisition": Q(open_to_purchase=True) | Q(open_to_asset_sale=True) | Q(open_to_license=True),
}
COUNT_NAMES = {
    ProductActivity.Kind.LIKE: "likes",
    ProductActivity.Kind.SAVE: "saves",
    ProductActivity.Kind.FOLLOW: "followers",
    ProductActivity.Kind.INTEREST: "interested",
    ProductActivity.Kind.TEST: "testers",
}


def product_metrics(product):
    visitor_counts = product.visitors.aggregate(views=Sum("views", default=0), unique_visitors=Count("pk"))
    engagement = dict(
        product.activities.filter(user__is_active=True).values("kind").annotate(total=Count("pk")).values_list("kind", "total")
    )
    return {**visitor_counts, **{name: engagement.get(kind, 0) for kind, name in COUNT_NAMES.items()}}


def record_view(product, request):
    if request.user.is_authenticated:
        identity = f"user:{request.user.pk}"
    else:
        if not request.session.session_key:
            request.session.create()
        identity = f"session:{request.session.session_key}"
    identifier = salted_hmac("spark.product-visitor", identity, algorithm="sha256").hexdigest()
    now = timezone.now()
    visitor, _ = ProductVisitor.objects.get_or_create(
        product=product, identifier=identifier, defaults={"last_viewed_at": now}
    )
    ProductVisitor.objects.filter(pk=visitor.pk).update(views=F("views") + 1, last_viewed_at=now)


def ranked_products(queryset, mode):
    since = timezone.now() - timedelta(days=30) if mode == "trending" else None
    activities = ProductActivity.objects.filter(product_id=OuterRef("pk"), user__is_active=True)
    if since:
        activities = activities.filter(created_at__gte=since)

    signal = activities.values("product_id").annotate(
        score=Count("pk", filter=Q(kind=ProductActivity.Kind.LIKE))
        + Count("pk", filter=Q(kind__in=[ProductActivity.Kind.SAVE, ProductActivity.Kind.FOLLOW]))
        + 3 * Count("pk", filter=Q(kind=ProductActivity.Kind.INTEREST))
        + 4 * Count("pk", filter=Q(kind=ProductActivity.Kind.TEST))
    ).values("score")

    visitors = ProductVisitor.objects.filter(product_id=OuterRef("pk"))
    if since:
        visitors = visitors.filter(last_viewed_at__gte=since)
    visitor_count = visitors.values("product_id").annotate(total=Count("pk")).values("total")
    activity_score = Coalesce(Subquery(signal, output_field=IntegerField()), Value(0))
    view_score = Coalesce(Subquery(visitor_count, output_field=IntegerField()), Value(0))
    response_score = Value(0)
    for relation, weight in (("contributions", 2), ("validation_feedback", 5)):
        model = queryset.model._meta.get_field(relation).related_model
        responses = model.objects.filter(product_id=OuterRef("pk"), author__is_active=True, is_visible=True)
        if since:
            responses = responses.filter(created_at__gte=since)
        response_count = responses.values("product_id").annotate(total=Count("pk")).values("total")
        response_score += weight * Coalesce(Subquery(response_count, output_field=IntegerField()), Value(0))
    return queryset.annotate(discovery_score=activity_score + view_score + response_score).order_by(
        "-discovery_score", "-published_at", "-pk"
    )


def list_products():
    return Product.objects.public().select_related("category", "creator").prefetch_related("media")


def category_listing():
    return Category.objects.annotate(
        public_count=Count("products", filter=Q(products__in=Product.objects.public())),
    ).order_by("name", "pk")


def filter_products(products, *, category=None, query="", stage="", collection="", sort="latest"):
    if category:
        products = products.filter(category=category)
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(summary__icontains=query) | Q(tags__icontains=query)
            | Q(description__icontains=query) | Q(problem__icontains=query)
            | Q(creator__username__icontains=query) | Q(category__name__icontains=query)
        )
    if stage in Product.Stage.values:
        products = products.filter(status=stage)
    if collection in FILTERS:
        products = products.filter(FILTERS[collection])
    if collection == "launched":
        products = products.filter(launched_at__gte=timezone.now() - timedelta(days=60))
    if sort in ("trending", "popular"):
        products = ranked_products(products, sort)
    elif sort == "updated":
        products = products.order_by("-updated_at", "-pk")
    elif collection == "launched":
        products = products.order_by("-launched_at", "-pk")
    return products


def product_is_public(product):
    return product.state == Product.State.PUBLISHED and not product.is_hidden and product.creator.is_active


def get_visible_product(slug, user):
    products = Product.objects.select_related("creator", "category").prefetch_related("media")
    query = Q(state=Product.State.PUBLISHED, is_hidden=False, creator__is_active=True)
    if user.is_authenticated:
        query |= Q(creator=user)
    return get_object_or_404(products.filter(query), slug=slug)


def can_engage(product, user):
    return user.pk != product.creator_id and not is_blocked(user, product.creator)


def set_product_activity(product, user, kind, *, selected):
    with transaction.atomic():
        get_object_or_404(Product.objects.public().select_for_update().only("id"), pk=product.pk)
        if not user.is_authenticated or not can_engage(product, user):
            raise PermissionDenied
        if selected:
            ProductActivity.objects.get_or_create(user=user, product=product, kind=kind)
        else:
            ProductActivity.objects.filter(user=user, product=product, kind=kind).delete()


@contextmanager
def _product_media_transaction():
    created_files = []
    try:
        with transaction.atomic():
            yield created_files
    except Exception:
        for storage, name in created_files:
            storage.delete(name)
        raise


def save_product(form, user, publishing):
    with _product_media_transaction() as created_files:
        product = form.save(commit=False)
        product.creator = user
        if publishing:
            product.state = Product.State.PUBLISHED
        if product.pk:
            fields = [*form._meta.fields, "updated_at"]
            if publishing:
                fields.append("state")
            product.save(update_fields=fields)
        else:
            product.save()
        images = [
            (kind, form.cleaned_data[kind])
            for kind in (ProductMedia.Kind.LOGO, ProductMedia.Kind.COVER)
            if form.cleaned_data[kind]
        ]
        images.extend((ProductMedia.Kind.SCREENSHOT, upload) for upload in form.cleaned_data["screenshots"])
        if images:
            _store_product_images(product, images, created_files)
    return product


def save_product_images(product, images):
    with _product_media_transaction() as created_files:
        stored = _store_product_images(product, images, created_files)
        product.save(update_fields=["updated_at"])
    return stored


def _store_product_images(product, images, created_files):
    get_object_or_404(Product.objects.select_for_update().only("id"), pk=product.pk)
    screenshots = sum(kind == ProductMedia.Kind.SCREENSHOT for kind, _ in images)
    if screenshots and product.media.filter(kind=ProductMedia.Kind.SCREENSHOT).count() + screenshots > MAX_SCREENSHOTS:
        raise ValidationError("Remove a screenshot before adding more than eight.")
    stored = []
    for kind, upload in images:
        if kind != ProductMedia.Kind.SCREENSHOT:
            product.media.filter(kind=kind).delete()
        item = ProductMedia(product=product, kind=kind, content_type=upload.content_type)
        item.image.save(upload.name, upload, save=False)
        created_files.append((item.image.storage, item.image.name))
        item.save()
        stored.append(item)
    return stored


def open_product_image(image, user):
    if not product_is_public(image.product) and user.pk != image.product.creator_id:
        raise Http404
    if image.content_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise Http404
    try:
        return image.image.open("rb")
    except FileNotFoundError:
        raise Http404 from None


def publish_update(product, form):
    with transaction.atomic():
        get_object_or_404(Product.objects.public().select_for_update().only("id"), pk=product.pk)
        update = form.save(commit=False)
        update.product = product
        update.save()
        product.save(update_fields=["updated_at"])
        blocked = blocked_ids(product.creator)
        follows = product.activities.filter(
            kind=ProductActivity.Kind.FOLLOW, user__is_active=True
        ).exclude(user_id__in=blocked).select_related("user")
        for follow in follows:
            notify(
                follow.user, f"{product.name} posted an update.",
                f"{product.get_absolute_url()}?tab=updates#community",
            )
    return update
