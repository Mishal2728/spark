from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, Q, Subquery
from django.shortcuts import get_object_or_404
from django.urls import reverse

from community.services import blocked_ids, is_blocked, notify

from .forms import StatusForm
from .models import Contribution, Feedback, SuggestionVote


TABS = (
    ("feedback", "Feedback"),
    ("reviews", "Reviews"),
    ("suggestions", "Suggestions"),
    ("discussion", "Discussion"),
    ("updates", "Updates"),
)
TAB_KINDS = {
    "reviews": (Contribution.Kind.REVIEW,),
    "suggestions": Contribution.SUGGESTION_KINDS,
    "discussion": (Contribution.Kind.DISCUSSION,),
}


def visible_content(queryset):
    return queryset.filter(is_visible=True, author__is_active=True)


def thread_url(item):
    route = "feedback_thread" if isinstance(item, Feedback) else "thread"
    return reverse(f"validation:{route}", args=(item.pk,))


def validation_context(product, request, tab):
    """Context for tabs rendered in the product page and its linked previews."""
    if tab not in dict(TABS):
        tab = "feedback"
    entries = None
    hidden_author_ids = blocked_ids(request.user)
    visible_replies = Q(replies__is_visible=True, replies__author__is_active=True) & ~Q(
        replies__author_id__in=hidden_author_ids
    )
    already_responded = False
    if tab == "feedback":
        entries = visible_content(product.validation_feedback).annotate(reply_count=Count(
            "replies", filter=visible_replies
        ))
        if request.user.is_authenticated:
            already_responded = product.validation_feedback.filter(author=request.user).exists()
    elif tab in TAB_KINDS:
        entries = visible_content(product.contributions).filter(kind__in=TAB_KINDS[tab]).annotate(
            vote_count=Count("votes", distinct=True, filter=Q(votes__user__is_active=True)),
            reply_count=Count("replies", distinct=True, filter=visible_replies),
        )
    if entries is not None:
        entries = entries.exclude(author_id__in=hidden_author_ids).select_related("author").order_by("-created_at", "-pk")
    page = Paginator(entries, 8).get_page(request.GET.get("community_page")) if entries is not None else None
    return {
        "community_tab": tab,
        "community_entries": page,
        "already_responded": already_responded,
        "can_join_community": product.creator_id not in hidden_author_ids,
    }


def validation_metrics(product):
    """Aggregate actual views, distinct participant signals and response denominators."""
    from products.models import ProductActivity
    from products.services import product_metrics

    feedback = visible_content(product.validation_feedback)
    contributions = visible_content(product.contributions)
    testers = product.activities.filter(
        kind=ProductActivity.Kind.TEST, user__is_active=True
    ).values("user_id")
    self_reported_by_form = feedback.filter(tried=True).exclude(author_id__in=Subquery(testers)).count()
    ratings = feedback.aggregate(
        feedback_count=Count("id"),
        usefulness_average=Avg("usefulness"),
        usefulness_count=Count("usefulness"),
        satisfaction_average=Avg("satisfaction"),
        satisfaction_count=Count("satisfaction"),
        clarity_average=Avg("clarity"),
        clarity_count=Count("clarity"),
        purchase_yes=Count("id", filter=Q(purchase_interest=True)),
        purchase_responses=Count("purchase_interest"),
        recommend_yes=Count("id", filter=Q(recommend=True)),
        recommend_responses=Count("recommend"),
        regular_use_yes=Count("id", filter=Q(regular_use=True)),
        regular_use_responses=Count("regular_use"),
        solves_problem_yes=Count("id", filter=Q(solves_problem=True)),
        solves_problem_responses=Count("solves_problem"),
        completed_interest_yes=Count("id", filter=Q(completed_interest=True)),
        completed_interest_responses=Count("completed_interest"),
    )
    ratings["purchase_interest"] = ratings.pop("purchase_yes")
    metrics = product_metrics(product)
    metrics["testers"] = testers.count() + self_reported_by_form
    return {
        **metrics,
        **ratings,
        **contributions.aggregate(
            feature_request_count=Count("id", filter=Q(kind=Contribution.Kind.FEATURE)),
            suggestion_count=Count("id", filter=Q(kind__in=Contribution.SUGGESTION_KINDS)),
            review_count=Count("id", filter=Q(kind=Contribution.Kind.REVIEW)),
        ),
    }


def participant_required(user, product, *, allow_creator=False):
    if not user.is_authenticated or is_blocked(user, product.creator):
        raise PermissionDenied
    if user.pk == product.creator_id and not allow_creator:
        raise PermissionDenied


def visible_threads(model):
    return model.objects.public().select_related("product", "product__creator", "author")


def notify_participants(author, users, text, url):
    recipients = {user.pk: user for user in users if user.pk != author.pk and user.is_active}
    hidden_ids = blocked_ids(author)
    for recipient in recipients.values():
        if recipient.pk not in hidden_ids:
            notify(recipient, text, url)


def existing_feedback(product, user):
    feedback = product.validation_feedback.filter(author=user).first()
    if feedback is not None and not feedback.is_visible:
        raise PermissionDenied
    return feedback


def existing_review(product, user):
    review = product.contributions.filter(author=user, kind=Contribution.Kind.REVIEW).first()
    if review is not None and not review.is_visible:
        raise PermissionDenied
    return review


def lock_public_product(product):
    from products.models import Product

    get_object_or_404(Product.objects.public().only("pk").select_for_update(), pk=product.pk)


def save_feedback(product, user, values):
    with transaction.atomic():
        lock_public_product(product)
        participant_required(user, product)
        existing_feedback(product, user)
        response, created = Feedback.objects.update_or_create(
            author=user, product=product, defaults=values,
        )
        if created:
            notify_participants(user, [product.creator], f"New feedback on {product.name}", thread_url(response))
    return response, created


def save_contribution(product, user, form):
    kind = form.instance.kind
    with transaction.atomic():
        lock_public_product(product)
        participant_required(user, product, allow_creator=kind != Contribution.Kind.REVIEW)
        if kind == Contribution.Kind.REVIEW:
            existing_review(product, user)
            entry, created = Contribution.objects.update_or_create(
                product=product,
                author=user,
                kind=kind,
                defaults={field: form.cleaned_data[field] for field in ("title", "body", "rating")},
            )
        else:
            entry = form.save()
            created = True
        if created:
            notify_participants(
                user, [product.creator], f"New {entry.get_kind_display().lower()} on {product.name}", thread_url(entry),
            )
    return entry, created


def save_reply(entry, user, form, parent=None):
    with transaction.atomic():
        lock_public_product(entry.product)
        entry_type = type(entry)
        get_object_or_404(entry_type.objects.public(), pk=entry.pk)
        participant_required(user, entry.product, allow_creator=True)
        if is_blocked(user, entry.author):
            raise PermissionDenied
        reply = form.save(commit=False)
        reply.author = user
        reply.parent = parent
        if isinstance(entry, Feedback):
            reply.feedback = entry
        else:
            reply.contribution = entry
        reply.save()
        recipients = [entry.author, entry.product.creator]
        if parent:
            recipients.append(parent.author)
        notify_participants(
            user, recipients, f"New reply on {entry.product.name}", f"{thread_url(entry)}?page=last#reply-{reply.pk}"
        )
    return reply


def set_suggestion_vote(entry, user, selected):
    participant_required(user, entry.product, allow_creator=True)
    if user.pk == entry.author_id or is_blocked(user, entry.author):
        raise PermissionDenied
    if selected is True:
        SuggestionVote.objects.get_or_create(contribution=entry, user=user)
    elif selected is False:
        SuggestionVote.objects.filter(contribution=entry, user=user).delete()


def save_suggestion_status(entry_id, user, data):
    with transaction.atomic():
        entry = get_object_or_404(
            visible_threads(Contribution).select_for_update(), pk=entry_id, kind__in=Contribution.SUGGESTION_KINDS,
        )
        if user.pk != entry.product.creator_id:
            raise PermissionDenied
        previous = entry.status
        form = StatusForm(data, instance=entry)
        changed = form.is_valid() and entry.status != previous
        if changed:
            form.save()
            notify_participants(
                user, [entry.author], f"Your suggestion for {entry.product.name} is now {entry.get_status_display().lower()}",
                thread_url(entry),
            )
    return entry, form, changed
