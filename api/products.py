from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.forms.models import model_to_dict
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse

from products.forms import ProductForm, ProductImageField, ProductUpdateForm
from products.models import Category, Product, ProductActivity, ProductMedia
from products.services import (
    COLLECTIONS, SORTS, can_engage, category_listing, filter_products, get_visible_product, list_products,
    open_product_image, product_is_public, publish_update, record_view, save_product, save_product_images,
    set_product_activity,
)

from .http import endpoint, error, form_error, json_body, paginate, success, unauthorized


PRODUCT_FIELDS = ProductForm._meta.fields
BOOLEAN_FIELDS = {
    "seeking_feedback", "seeking_testers", "open_source", "seeking_collaborators",
    "open_to_partnership", "open_to_purchase", "open_to_license", "open_to_asset_sale",
}


def category_data(category):
    return {"id": category.pk, "name": category.name, "slug": category.slug}


def media_data(item):
    return {"id": item.pk, "kind": item.kind, "url": reverse("api:product-media", args=(item.pk,))}


def product_data(product, *, detail=False):
    data = {
        "id": product.pk,
        "slug": product.slug,
        "url": reverse("api:product", args=(product.slug,)),
        "name": product.name,
        "summary": product.summary,
        "state": product.state,
        "status": product.status,
        "availability": product.availability,
        "category": category_data(product.category) if product.category_id else None,
        "creator": {"id": product.creator_id, "username": product.creator.username},
        "seeking_feedback": product.seeking_feedback,
        "seeking_testers": product.seeking_testers,
        "open_source": product.open_source,
        "published_at": product.published_at,
        "updated_at": product.updated_at,
    }
    thumbnail = product.brand_media
    if thumbnail:
        data["thumbnail"] = media_data(thumbnail)
    if detail:
        data.update({
            field: getattr(product, field)
            for field in PRODUCT_FIELDS
            if field not in data
        })
        data.update({
            "is_hidden": product.is_hidden,
            "try_url": product.try_url,
            "media": [media_data(item) for item in product.media.all()],
            "inquiry_kinds": [
                kind for kind in ("general", "collaboration", "purchase", "license", "ownership", "partnership")
                if product.available_for(kind)
            ],
        })
    return data


def creator_required(user):
    if not user.profile.is_creator:
        raise PermissionDenied


def owned_product(slug, user, *, lock=False):
    creator_required(user)
    products = Product.objects.select_for_update() if lock else Product.objects.all()
    return get_object_or_404(products, creator=user, slug=slug)


def product_form(instance, data):
    errors = {}
    for name, value in data.items():
        if name == "publish" or name in BOOLEAN_FIELDS:
            if type(value) is not bool:
                errors[name] = ["Use a JSON boolean."]
        elif name == "category":
            if value is not None and (type(value) is not int or not 1 <= value <= 2**63 - 1):
                errors[name] = ["Use a category ID or null."]
        elif name not in PRODUCT_FIELDS:
            errors[name] = ["This field cannot be written."]
        elif not isinstance(value, str):
            errors[name] = ["Use a string."]
    if errors:
        return None, error("validation_error", "Check the product fields.", status=400, fields=errors)
    values = model_to_dict(instance, fields=PRODUCT_FIELDS)
    values.update({key: value for key, value in data.items() if key != "publish"})
    form = ProductForm(values, instance=instance, publishing=data.get("publish", False))
    if form.is_valid():
        return form, None
    return None, form_error(form)


@endpoint("GET")
def categories(request):
    return success(paginate(request, category_listing(), lambda item: {
        **category_data(item), "product_count": item.public_count,
    }))


@endpoint("GET", "POST", auth={"POST"}, rate=("api-products", 60, 60))
def products(request):
    if request.method == "POST":
        creator_required(request.user)
        data = json_body(request)
        form, invalid = product_form(Product(creator=request.user), data)
        if invalid is not None:
            return invalid
        product = save_product(form, request.user, data.get("publish", False))
        response = success(product_data(product, detail=True), status=201)
        response["Location"] = reverse("api:product", args=(product.slug,))
        return response

    entries = list_products()
    mine = request.GET.get("mine") == "true"
    activity = request.GET.get("activity")
    if mine or activity:
        if not request.user.is_authenticated:
            return unauthorized()
        if mine:
            entries = Product.objects.filter(creator=request.user).select_related("category", "creator").prefetch_related("media")
            state = request.GET.get("state")
            if state:
                if state not in Product.State.values:
                    return error("validation_error", "Choose a valid state.")
                entries = entries.filter(state=state)
        if activity:
            if activity not in ProductActivity.Kind.values:
                return error("validation_error", "Choose a valid activity.")
            entries = entries.filter(activities__user=request.user, activities__kind=activity)

    category_slug = request.GET.get("category")
    category = get_object_or_404(Category, slug=category_slug) if category_slug else None
    query = request.GET.get("q", "").strip()[:150]
    collection = request.GET.get("collection", "")
    sort = request.GET.get("sort", "latest")
    stage = request.GET.get("stage", "")
    if sort not in SORTS or stage and stage not in Product.Stage.values or collection and collection not in COLLECTIONS:
        return error("validation_error", "Choose a valid sort, stage or collection.")
    entries = filter_products(entries, category=category, query=query, stage=stage, collection=collection, sort=sort)
    return success(paginate(request, entries, product_data))


@endpoint("GET", "PATCH", "DELETE", auth={"PATCH", "DELETE"}, rate=("api-product", 60, 60))
def product_detail(request, slug):
    if request.method in ("GET", "HEAD"):
        product = get_visible_product(slug, request.user)
        public = product_is_public(product)
        if request.api_method == "GET" and public and request.user.is_authenticated and request.user.pk != product.creator_id:
            record_view(product, request)
        data = product_data(product, detail=True)
        data["can_engage"] = public and request.user.is_authenticated and can_engage(product, request.user)
        if request.user.is_authenticated:
            data["viewer_activities"] = list(product.activities.filter(user=request.user).values_list("kind", flat=True))
        return success(data)

    if request.method == "DELETE":
        owned_product(slug, request.user).delete()
        return success({"deleted": True})

    data = json_body(request)
    with transaction.atomic():
        product = owned_product(slug, request.user, lock=True)
        form, invalid = product_form(product, data)
        if invalid is not None:
            return invalid
        product = save_product(form, request.user, data.get("publish", False))
    return success(product_data(product, detail=True))


@endpoint("POST", auth="required", rate=("api-product-archive", 20, 60))
def archive(request, slug):
    product = owned_product(slug, request.user)
    product.state = Product.State.ARCHIVED
    product.save(update_fields=["state", "updated_at"])
    return success(product_data(product, detail=True))


@endpoint("PUT", "DELETE", auth="required", rate=("api-product-activity", 60, 60))
def activity(request, slug, kind):
    if kind not in ProductActivity.Kind.values:
        raise Http404
    product = get_object_or_404(Product.objects.public().select_related("creator"), slug=slug)
    selected = request.method == "PUT"
    set_product_activity(product, request.user, kind, selected=selected)
    return success({"kind": kind, "selected": selected})


def update_data(update):
    return {"id": update.pk, "title": update.title, "body": update.body, "created_at": update.created_at}


@endpoint("GET", "POST", auth={"POST"}, rate=("api-product-updates", 40, 60))
def updates(request, slug):
    product = get_object_or_404(Product.objects.public().select_related("creator"), slug=slug)
    if request.method in ("GET", "HEAD"):
        return success(paginate(request, product.updates.all(), update_data))

    creator_required(request.user)
    if request.user.pk != product.creator_id:
        raise Http404
    data = json_body(request)
    if any(not isinstance(value, str) or key not in ProductUpdateForm._meta.fields for key, value in data.items()):
        return error("validation_error", "Supply a title and body as strings.")
    form = ProductUpdateForm(data)
    if not form.is_valid():
        return form_error(form)
    return success(update_data(publish_update(product, form)), status=201)


@endpoint("POST", auth="required", rate=("api-product-upload", 20, 60))
def upload(request, slug):
    if request.content_type != "multipart/form-data":
        return error("unsupported_media_type", "Upload one image as multipart/form-data.", status=415)
    product = owned_product(slug, request.user)
    kind = request.POST.get("kind")
    if kind not in ProductMedia.Kind.values or len(request.FILES.getlist("image")) != 1 or len(request.FILES) != 1:
        return error("validation_error", "Supply one image and a kind of logo, cover or screenshot.")
    try:
        image = ProductImageField().clean(request.FILES["image"])
        item = save_product_images(product, [(kind, image)])[0]
    except ValidationError as exc:
        return error("validation_error", "Check the image upload.", fields={"image": exc.messages})
    result = success(media_data(item), status=201)
    result["Location"] = reverse("api:product-media", args=(item.pk,))
    return result


@endpoint("GET", "DELETE", auth={"DELETE"})
def media(request, pk):
    image = get_object_or_404(ProductMedia.objects.select_related("product__creator"), pk=pk)
    if request.method == "DELETE":
        creator_required(request.user)
        if image.product.creator_id != request.user.pk:
            raise Http404
        image.delete()
        return success({"deleted": True})
    file = open_product_image(image, request.user)
    return FileResponse(
        file, content_type=image.content_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
