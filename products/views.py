from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from accounts.security import rate_limit

from .forms import ProductForm, ProductUpdateForm
from .models import Category, Product, ProductActivity, ProductMedia
from .services import (
    COLLECTIONS, FILTERS, SORTS, can_engage, category_listing, filter_products,
    get_visible_product, list_products, open_product_image, product_is_public,
    publish_update, record_view, save_product, set_product_activity,
)


ENGAGEMENT_BUTTONS = {
    ProductActivity.Kind.LIKE: ("Support", "Supported"),
    ProductActivity.Kind.SAVE: ("Save", "Saved"),
    ProductActivity.Kind.FOLLOW: ("Follow product", "Following product"),
    ProductActivity.Kind.INTEREST: ("Express interest", "Interested"),
    ProductActivity.Kind.TEST: ("I tried this product", "I reported trying this product"),
}
EDITOR_SECTIONS = [
    ("overview", "Overview", ["name", "summary", "category", "status", "description", "tags"]),
    ("problem", "Problem and solution", ["problem", "solution", "audience", "features"]),
    ("media", "Media and access", ["logo", "cover", "screenshots", "availability", "access_url", "website", "demo_url"]),
    ("validation", "Testing and feedback", ["feedback_request", "seeking_feedback", "seeking_testers", "open_source"]),
    ("inquiries", "Collaboration and inquiries", [
        "seeking_collaborators", "open_to_partnership", "open_to_purchase", "open_to_license", "open_to_asset_sale",
    ]),
]
COMMUNITY_TABS = {
    "feedback": "Feedback",
    "reviews": "Reviews",
    "discussion": "Discussion",
    "suggestions": "Suggestions",
    "updates": "Updates",
}


@require_safe
def categories(request):
    return render(request, "products/categories.html", {"categories": category_listing(), "indexable": True})


@require_safe
def discover(request, slug=None):
    category_slug = slug or request.GET.get("category", "")
    category = get_object_or_404(Category, slug=category_slug) if category_slug else None
    query = request.GET.get("q", "").strip()[:150]
    collection = request.GET.get("collection", "")
    sort = request.GET.get("sort", "latest")
    stage = request.GET.get("stage", "")
    if sort not in SORTS:
        sort = "latest"
    products = filter_products(list_products(), category=category, query=query, stage=stage, collection=collection, sort=sort)

    board = []
    show_collections = not (category or query or stage or sort != "latest" or request.GET.get("page"))
    if show_collections and not collection:
        base = list_products()
        board = [
            ("Test a product", "testers", list(base.filter(seeking_testers=True)[:3])),
            ("Give feedback", "feedback", list(base.filter(seeking_feedback=True)[:3])),
            ("Work together", "collaboration", list(base.filter(FILTERS["collaboration"])[:3])),
        ]
    # A maker may be asking for several kinds of help. Feature them once.
    featured_ids = set()
    lanes = []
    for label, key, candidates in board:
        item = next((item for item in candidates if item.pk not in featured_ids), None)
        if item:
            featured_ids.add(item.pk)
            lanes.append((label, key, item))
    board = lanes
    page = Paginator(products, 12).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    if category_slug:
        params["category"] = category_slug
    return render(request, "products/discover.html", {
        "indexable": True,
        "category": category, "categories": Category.objects.all(), "query": query, "stage": stage,
        "stages": Product.Stage.choices, "collection": collection, "collections": COLLECTIONS.items(),
        "sort": sort, "sorts": SORTS.items(), "board": board, "show_collections": show_collections,
        "page": page, "page_params": params.urlencode(),
    })


@require_safe
def detail(request, slug):
    from validation.services import validation_context

    product = get_visible_product(slug, request.user)
    owner = request.user.is_authenticated and request.user.pk == product.creator_id
    public = product_is_public(product)
    if public and not owner and request.method == "GET":
        record_view(product, request)
    can_interact = public and can_engage(product, request.user)
    active_actions = product.activities.filter(user=request.user).values_list("kind", flat=True) if (
        request.user.is_authenticated
    ) else []
    active_actions = set(active_actions)
    related = list_products().exclude(pk=product.pk).filter(category=product.category)[:4] if product.category else []
    media = {kind: [] for kind in ProductMedia.Kind.values}
    for item in product.media.all():
        media[item.kind].append(item)
    tab = request.GET.get("tab", "feedback")
    if tab not in COMMUNITY_TABS:
        tab = "feedback"
    context = validation_context(product, request, tab) if tab != "updates" else {}
    context.update({
        "indexable": public, "page_description": product.summary if public else "",
        "product": product, "owner": owner, "public": public, "can_interact": can_interact,
        "related": related, "logo": next(iter(media["logo"]), None),
        "cover": next(iter(media["cover"]), None), "screenshots": media["screenshot"],
        "actions": [(kind, selected if kind in active_actions else label, kind in active_actions)
                    for kind, (label, selected) in ENGAGEMENT_BUTTONS.items()],
        "tab": tab, "tabs": COMMUNITY_TABS.items(),
        "inquiry_options": [
            (kind, label) for kind, label in [
                ("collaboration", "Discuss collaboration"), ("partnership", "Discuss partnership"),
                ("purchase", "Ask about acquisition"), ("license", "Ask about licensing"),
                ("ownership", "Ask about product assets"),
            ] if product.available_for(kind)
        ],
    })
    if tab == "updates":
        context["updates"] = Paginator(product.updates.all(), 10).get_page(request.GET.get("page"))
        context["page_params"] = "tab=updates"
    return render(request, "products/detail.html", context)


@login_required
@require_POST
@rate_limit("product-activity", maximum=50, seconds=60)
def action(request, slug, kind):
    if kind not in ProductActivity.Kind.values:
        raise Http404
    product = get_object_or_404(Product.objects.public().select_related("creator"), slug=slug)
    selected = request.POST.get("selected")
    if selected not in ("0", "1"):
        raise PermissionDenied
    set_product_activity(product, request.user, kind, selected=selected == "1")
    return redirect(f"{product.get_absolute_url()}#product-actions")


def require_creator(request):
    if not getattr(getattr(request.user, "profile", None), "is_creator", False):
        raise PermissionDenied("Set up a creator profile before publishing products.")


@login_required
@require_safe
def manage(request):
    require_creator(request)
    products = Product.objects.filter(creator=request.user).select_related("category").prefetch_related("media")
    state = request.GET.get("state", Product.State.PUBLISHED)
    if state not in Product.State.values:
        state = Product.State.PUBLISHED
    page = Paginator(products.filter(state=state).order_by("-updated_at", "-pk"), 12).get_page(request.GET.get("page"))
    return render(request, "products/manage.html", {
        "state": state, "states": Product.State.choices, "page": page, "page_params": f"state={state}",
    })


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("product-writing", maximum=12, seconds=60)
def edit(request, slug=None):
    if slug is None and request.method == "GET" and not request.user.profile.is_creator:
        return redirect(f"{reverse('creator_setup')}?next={reverse('products:create')}")
    require_creator(request)
    product = get_object_or_404(Product, creator=request.user, slug=slug) if slug else None
    incoming = request.POST if request.method == "POST" else None
    publishing = bool(incoming and incoming.get("intent") == "publish")
    form = ProductForm(incoming, request.FILES or None, instance=product, publishing=publishing)
    if request.method == "POST" and form.is_valid():
        try:
            product = save_product(form, request.user, publishing)
        except ValidationError as error:
            form.add_error("screenshots", error)
        else:
            if publishing:
                messages.success(request, "Product published.")
            elif product.state == Product.State.DRAFT:
                messages.success(request, "Draft saved.")
            else:
                messages.success(request, "Changes saved.")
            return redirect(product)
    sections = [(anchor, label, [form[name] for name in fields]) for anchor, label, fields in EDITOR_SECTIONS]
    return render(request, "products/edit.html", {
        "form": form, "product": product, "sections": sections,
    })


@login_required
@require_POST
@rate_limit("product-writing", maximum=12, seconds=60)
def archive(request, slug):
    require_creator(request)
    product = get_object_or_404(Product, creator=request.user, slug=slug)
    product.state = Product.State.ARCHIVED
    product.save(update_fields=["state", "updated_at"])
    messages.success(request, "Product archived.")
    return redirect("products:manage")


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("product-writing", maximum=12, seconds=60)
def delete(request, slug):
    require_creator(request)
    product = get_object_or_404(Product, creator=request.user, slug=slug)
    if request.method == "POST":
        product.delete()
        messages.success(request, "Product deleted.")
        return redirect("products:manage")
    return render(request, "products/delete.html", {"product": product})


@login_required
@require_POST
@rate_limit("product-writing", maximum=12, seconds=60)
def remove_media(request, pk):
    require_creator(request)
    media = get_object_or_404(ProductMedia.objects.select_related("product"), pk=pk, product__creator=request.user)
    product = media.product
    media.delete()
    messages.success(request, "Image removed.")
    return redirect("products:edit", slug=product.slug)


@require_safe
def media(request, pk):
    image = get_object_or_404(ProductMedia.objects.select_related("product__creator"), pk=pk)
    file = open_product_image(image, request.user)
    response = FileResponse(file, content_type=image.content_type)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("product-writing", maximum=12, seconds=60)
def update_create(request, slug):
    require_creator(request)
    product = get_object_or_404(Product.objects.public(), creator=request.user, slug=slug)
    form = ProductUpdateForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        publish_update(product, form)
        messages.success(request, "Update published.")
        return redirect(f"{product.get_absolute_url()}?tab=updates#community")
    return render(request, "products/update_form.html", {"form": form, "product": product})
