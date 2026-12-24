from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from accounts.security import rate_limit
from community.services import blocked_ids
from products.models import Product

from .forms import ContributionForm, FeedbackForm, ReplyForm, StatusForm, TestContextForm
from .models import Contribution, Feedback
from .services import (
    TAB_KINDS, existing_feedback, existing_review, participant_required, save_contribution,
    save_feedback, save_reply, save_suggestion_status, set_suggestion_vote, thread_url,
    validation_metrics, visible_content, visible_threads,
)


CONTRIBUTION_ACTIONS = {
    "reviews": ("Write a review", "Publish review", Contribution.Kind.REVIEW),
    "suggestions": ("Suggest an improvement", "Post suggestion", None),
    "discussion": ("Start a discussion", "Post discussion", Contribution.Kind.DISCUSSION),
}


def public_product(product_id):
    return get_object_or_404(Product.objects.public().select_related("creator"), pk=product_id)


def community_link(product, tab="feedback"):
    return f"{product.get_absolute_url()}?tab={tab}#community"


def community(request, product_id):
    return redirect(community_link(public_product(product_id)))


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("product-feedback", maximum=12, seconds=60)
def submit(request, product_id):
    product = public_product(product_id)
    participant_required(request.user, product)
    feedback = existing_feedback(product, request.user)
    session_key = "spark_feedback_context"
    drafts = request.session.get(session_key, {})
    product_key = str(product.pk)
    reflect_url = f"{reverse('validation:submit', args=(product.pk,))}?step=reflect"

    if request.GET.get("step") == "reflect" and product_key in drafts:
        context = drafts[product_key]
        form = FeedbackForm(request.POST if request.method == "POST" else None, instance=feedback, product=product)
        if request.method == "POST" and form.is_valid():
            values = {
                field: form.cleaned_data[field]
                for field in form.fields
            }
            response, created = save_feedback(product, request.user, {**context, **values})
            drafts.pop(product_key, None)
            request.session[session_key] = drafts
            messages.success(request, "Feedback sent." if created else "Feedback updated.")
            return redirect(thread_url(response))
        return render(request, "validation/feedback_form.html", {
            "product": product, "form": form, "step": 2, "feedback": feedback, "test_context": context
        })

    initial = drafts.get(product_key)
    if initial is None and feedback:
        initial = {"tried": feedback.tried, "test_context": feedback.test_context}
    if initial is not None:
        initial = {**initial, "tried": "yes" if initial["tried"] else "no"}
    form = TestContextForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST" and form.is_valid():
        drafts.pop(product_key, None)
        drafts[product_key] = form.cleaned_data
        request.session[session_key] = dict(list(drafts.items())[-10:])
        return redirect(reflect_url)
    return render(request, "validation/feedback_form.html", {
        "product": product, "form": form, "step": 1, "feedback": feedback
    })


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("product-contribution", maximum=8, seconds=60)
def contribute(request, product_id, tab):
    if tab not in CONTRIBUTION_ACTIONS:
        raise Http404
    product = public_product(product_id)
    participant_required(request.user, product, allow_creator=tab != "reviews")
    heading, action, kind = CONTRIBUTION_ACTIONS[tab]
    previous = None
    if kind == Contribution.Kind.REVIEW:
        previous = existing_review(product, request.user)
    instance = previous or Contribution(product=product, author=request.user)
    if kind:
        instance.kind = kind
    form = ContributionForm(request.POST if request.method == "POST" else None, tab=tab, instance=instance)
    if request.method == "POST" and form.is_valid():
        contribution, _ = save_contribution(product, request.user, form)
        messages.success(request, "Review updated." if previous else f"{contribution.get_kind_display()} posted.")
        return redirect(thread_url(contribution))
    return render(request, "validation/contribution_form.html", {
        "product": product, "form": form, "heading": "Edit your review" if previous else heading,
        "action": "Save review" if previous else action, "back_url": community_link(product, tab)
    })


@require_http_methods(["GET", "POST"])
@rate_limit("thread-reply", maximum=12, seconds=60)
def thread(request, entry_id, entry_type):
    model = Feedback if entry_type == "feedback" else Contribution
    entry = get_object_or_404(visible_threads(model), pk=entry_id)
    product = entry.product
    hidden_author_ids = blocked_ids(request.user)
    replies = visible_content(entry.replies).exclude(author_id__in=hidden_author_ids).select_related("author", "parent__author")
    reply_to = None
    parent_id = request.POST.get("parent") if request.method == "POST" else request.GET.get("reply_to")
    if parent_id:
        if not parent_id.isdecimal() or len(parent_id) > 18:
            raise Http404
        reply_to = get_object_or_404(replies, pk=parent_id)
    user = request.user
    is_owner = user.pk == product.creator_id
    can_reply = user.is_authenticated and not {product.creator_id, entry.author_id} & hidden_author_ids
    form = ReplyForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if not user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not can_reply:
            raise PermissionDenied
        if form.is_valid():
            reply = save_reply(entry, user, form, reply_to)
            reply_url = f"{thread_url(entry)}?page=last#reply-{reply.pk}"
            messages.success(request, "Reply posted.")
            return redirect(reply_url)

    paginator = Paginator(replies, 20)
    page_number = request.GET.get("page")
    tab = entry_type
    if entry_type == "contribution":
        tab = next(key for key, kinds in TAB_KINDS.items() if entry.kind in kinds)
    is_feedback = entry_type == "feedback"
    is_suggestion = not is_feedback and entry.is_suggestion
    return render(request, "validation/thread.html", {
        "product": product,
        "entry": entry,
        "is_feedback": is_feedback,
        "reply_to": reply_to,
        "reply_page": paginator.get_page(paginator.num_pages if page_number == "last" else page_number),
        "reply_form": form,
        "can_reply": can_reply,
        "back_url": community_link(product, tab),
        "hidden_author_ids": hidden_author_ids,
        "private_feedback": is_feedback and user.pk in (product.creator_id, entry.author_id),
        "status_form": StatusForm(instance=entry) if is_suggestion and is_owner else None,
        "has_voted": user.is_authenticated and is_suggestion and entry.votes.filter(user=user).exists(),
        "vote_count": entry.votes.filter(user__is_active=True).count() if is_suggestion else 0,
        "show_suggestion": is_suggestion,
    })


@login_required
@require_POST
@rate_limit("suggestion-vote", maximum=50, seconds=60)
def vote(request, entry_id):
    entry = get_object_or_404(visible_threads(Contribution), pk=entry_id, kind__in=Contribution.SUGGESTION_KINDS)
    vote_action = request.POST.get("vote")
    selected = None if vote_action not in ("add", "remove") else vote_action == "add"
    set_suggestion_vote(entry, request.user, selected)
    if selected is not None:
        messages.success(request, "Vote recorded." if selected else "Vote removed.")
    return redirect(thread_url(entry))


@login_required
@require_POST
@rate_limit("suggestion-status", maximum=20, seconds=60)
def status(request, entry_id):
    entry, form, changed = save_suggestion_status(entry_id, request.user, request.POST)
    if changed:
        messages.success(request, "Suggestion status updated.")
    elif not form.is_valid():
        messages.error(request, "Choose a suggestion status from the list.")
    return redirect(thread_url(entry))


@login_required
def analytics(request, product_id):
    product = get_object_or_404(Product, pk=product_id, creator=request.user)
    return render(request, "validation/analytics.html", {
        "product": product, "metrics": validation_metrics(product)
    })
