from django.core.exceptions import PermissionDenied
from django.db.models import Count, Exists, OuterRef, Q, Value
from django.shortcuts import get_object_or_404
from django.urls import reverse

from community.services import blocked_ids
from products.models import Product
from validation.forms import ContributionForm, FeedbackForm, ReplyForm, TestContextForm
from validation.models import Contribution, Feedback, SuggestionVote
from validation.services import (
    existing_feedback, existing_review, participant_required, save_contribution,
    save_feedback, save_reply, save_suggestion_status, set_suggestion_vote, validation_metrics,
    visible_content, visible_threads,
)

from .http import endpoint, error, form_error, json_body, paginate, success


PUBLIC_FEEDBACK = ("tried", "test_context", "usefulness", "body")
PRIVATE_FEEDBACK = (
    "solves_problem", "regular_use", "recommend", "clarity", "satisfaction",
    "completed_interest", "purchase_interest", "missing_features", "issues",
)
FEEDBACK_FLAGS = {
    "tried", "solves_problem", "regular_use", "recommend", "completed_interest", "purchase_interest",
}
FEEDBACK_RATINGS = {"usefulness", "clarity", "satisfaction"}


def public_product(slug):
    return get_object_or_404(Product.objects.public().select_related("creator"), slug=slug)


def author_data(user):
    return {"id": user.pk, "username": user.username}


def entry_data(item, kind):
    return {
        "id": item.pk,
        "url": reverse(f"api:{kind}-thread", args=(item.pk,)),
        "replies_url": reverse(f"api:{kind}-replies", args=(item.pk,)),
        "product": item.product.slug,
        "author": author_data(item.author),
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def feedback_data(item, user):
    fields = PUBLIC_FEEDBACK
    if user.pk in (item.product.creator_id, item.author_id):
        fields += PRIVATE_FEEDBACK
    return {**entry_data(item, "feedback"), **{field: getattr(item, field) for field in fields}}


def contributions_with_votes(entries, user):
    voted = (
        Exists(SuggestionVote.objects.filter(contribution_id=OuterRef("pk"), user=user))
        if user.is_authenticated else Value(False)
    )
    return entries.annotate(
        vote_count=Count("votes", filter=Q(votes__user__is_active=True)),
        viewer_voted=voted,
    ).order_by("-created_at", "-pk")


def contribution_data(item):
    data = {
        **entry_data(item, "contribution"),
        "kind": item.kind, "title": item.title, "body": item.body, "rating": item.rating,
    }
    if item.is_suggestion:
        data.update({"status": item.status, "vote_count": item.vote_count, "viewer_voted": item.viewer_voted})
    return data


def feedback_form_input(data, product):
    normalized = {}
    errors = {}
    for key, value in data.items():
        if key not in (*PUBLIC_FEEDBACK, *PRIVATE_FEEDBACK):
            errors[key] = ["This field cannot be written."]
        elif key == "purchase_interest" and not product.open_to_purchase:
            errors[key] = ["This product is not accepting purchase inquiries."]
        elif key in FEEDBACK_FLAGS:
            if type(value) is bool or value is None and key != "tried":
                normalized[key] = "" if value is None else "yes" if value else "no"
            else:
                errors[key] = ["Use a JSON boolean. Optional answers may be null."]
        elif key in FEEDBACK_RATINGS:
            if type(value) is int and 1 <= value <= 5:
                normalized[key] = value
            else:
                errors[key] = ["Use an integer from 1 to 5."]
        elif isinstance(value, str):
            normalized[key] = value
        else:
            errors[key] = ["Use a string."]
    return normalized, errors


@endpoint("GET", "PUT", auth={"PUT"}, rate=("api-feedback", 45, 60))
def feedback(request, slug):
    product = public_product(slug)
    user = request.user
    if request.method in ("GET", "HEAD"):
        entries = visible_content(product.validation_feedback).exclude(
            author_id__in=blocked_ids(user),
        ).select_related("author", "product")
        return success(paginate(request, entries, lambda item: feedback_data(item, user)))

    participant_required(user, product)
    data, errors = feedback_form_input(json_body(request), product)
    if errors:
        return error("validation_error", "Check the feedback fields.", fields=errors)
    context = TestContextForm(data)
    form = FeedbackForm(data, instance=existing_feedback(product, user), product=product)
    if not context.is_valid():
        return form_error(context)
    if not form.is_valid():
        return form_error(form)

    values = {field: form.cleaned_data[field] for field in form.fields}
    item, created = save_feedback(product, user, {**context.cleaned_data, **values})
    response = success(feedback_data(item, user), status=201 if created else 200)
    response["Location"] = reverse("api:feedback-thread", args=(item.pk,))
    return response


@endpoint("GET", "POST", auth={"POST"}, rate=("api-contributions", 45, 60))
def contributions(request, slug):
    product = public_product(slug)
    user = request.user
    if request.method in ("GET", "HEAD"):
        entries = visible_content(product.contributions).exclude(
            author_id__in=blocked_ids(user),
        ).select_related("author", "product")
        kind = request.GET.get("kind")
        if kind:
            if kind not in Contribution.Kind.values:
                return error("validation_error", "Choose a valid contribution kind.")
            entries = entries.filter(kind=kind)
        return success(paginate(request, contributions_with_votes(entries, user), contribution_data))

    data = json_body(request)
    kind = data.get("kind")
    if kind not in Contribution.Kind.values:
        return error("validation_error", "Choose a valid contribution kind.", fields={"kind": ["Unknown kind."]})
    expected = {"kind", "title", "body"}
    if kind == Contribution.Kind.REVIEW:
        expected.add("rating")
    errors = {}
    for key, value in data.items():
        if key not in expected:
            errors[key] = ["This field cannot be written."]
        elif key == "rating":
            if type(value) is not int or not 1 <= value <= 5:
                errors[key] = ["Use an integer from 1 to 5."]
        elif not isinstance(value, str):
            errors[key] = ["Use a string."]
    if errors:
        return error("validation_error", "Check the contribution fields.", fields=errors)
    participant_required(user, product, allow_creator=kind != Contribution.Kind.REVIEW)
    if kind == Contribution.Kind.REVIEW:
        tab = "reviews"
        instance = existing_review(product, user)
    elif kind == Contribution.Kind.DISCUSSION:
        tab = "discussion"
        instance = None
    else:
        tab = "suggestions"
        instance = None
    instance = instance or Contribution(product=product, author=user, kind=kind)
    form = ContributionForm(data, tab=tab, instance=instance)
    if not form.is_valid():
        return form_error(form)
    entry, created = save_contribution(product, user, form)
    response = success(contribution_data(contribution_item(entry.pk, user)), status=201 if created else 200)
    response["Location"] = reverse("api:contribution-thread", args=(entry.pk,))
    return response


def contribution_item(pk, user, *, suggestion=False):
    entries = visible_threads(Contribution).exclude(author_id__in=blocked_ids(user))
    if suggestion:
        entries = entries.filter(kind__in=Contribution.SUGGESTION_KINDS)
    return get_object_or_404(contributions_with_votes(entries, user), pk=pk)


def thread_item(pk, user, kind):
    if kind == "feedback":
        entries = visible_threads(Feedback).exclude(author_id__in=blocked_ids(user))
        return get_object_or_404(entries, pk=pk)
    return contribution_item(pk, user)


@endpoint("GET")
def thread(request, pk, kind):
    item = thread_item(pk, request.user, kind)
    return success(feedback_data(item, request.user) if kind == "feedback" else contribution_data(item))


def reply_data(reply, creator_id, hidden):
    parent = reply.parent
    return {
        "id": reply.pk,
        "author": author_data(reply.author),
        "body": reply.body,
        "creator_reply": reply.author_id == creator_id,
        "parent_id": parent.pk if parent and parent.is_visible and parent.author.is_active and parent.author_id not in hidden else None,
        "created_at": reply.created_at,
    }


@endpoint("GET", "POST", auth={"POST"}, rate=("api-contribution-replies", 45, 60))
def replies(request, pk, kind):
    user = request.user
    item = thread_item(pk, user, kind)
    hidden = blocked_ids(user)
    entries = visible_content(item.replies).exclude(author_id__in=hidden).select_related(
        "author", "parent__author",
    )
    if request.method in ("GET", "HEAD"):
        return success(paginate(request, entries, lambda reply: reply_data(reply, item.product.creator_id, hidden)))

    if {item.product.creator_id, item.author_id} & hidden:
        raise PermissionDenied
    payload = json_body(request)
    parent_id = payload.get("parent_id")
    if parent_id is not None and (type(parent_id) is not int or not 1 <= parent_id <= 2**63 - 1):
        return error("validation_error", "Use a reply ID or null.")
    if set(payload) - {"body", "parent_id"} or "body" in payload and not isinstance(payload["body"], str):
        return error("validation_error", "Supply the reply body as a string.")
    parent = get_object_or_404(entries, pk=parent_id) if parent_id is not None else None
    form = ReplyForm(payload)
    if not form.is_valid():
        return form_error(form)
    reply = save_reply(item, user, form, parent)
    return success(reply_data(reply, item.product.creator_id, hidden), status=201)


@endpoint("PUT", "DELETE", auth="required", rate=("api-suggestion-vote", 60, 60))
def vote(request, pk):
    entry = contribution_item(pk, request.user, suggestion=True)
    set_suggestion_vote(entry, request.user, request.method == "PUT")
    return success(contribution_data(contribution_item(pk, request.user, suggestion=True)))


@endpoint("PUT", auth="required", rate=("api-suggestion-status", 20, 60))
def status(request, pk):
    payload = json_body(request)
    if set(payload) != {"status"} or not isinstance(payload["status"], str):
        return error("validation_error", "Supply a suggestion status as a string.")
    contribution_item(pk, request.user, suggestion=True)
    entry, form, _ = save_suggestion_status(pk, request.user, payload)
    if not form.is_valid():
        return form_error(form)
    return success(contribution_data(contribution_item(entry.pk, request.user, suggestion=True)))


@endpoint("GET", auth="required")
def analytics(request, slug):
    product = get_object_or_404(Product, slug=slug, creator=request.user)
    return success({"product": product.slug, "metrics": validation_metrics(product)})
