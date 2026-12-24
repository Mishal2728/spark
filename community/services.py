from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from accounts.models import Block
from products.models import Product

from .models import Conversation, Message, Notification, Problem, ProblemComment, ProblemReaction, Proposal


def is_creator(user):
    return user.is_authenticated and getattr(getattr(user, "profile", None), "is_creator", False)


def is_blocked(user, other):
    if not user.is_authenticated or user.pk == other.pk:
        return False
    return Block.objects.filter(Q(blocker=user, blocked=other) | Q(blocker=other, blocked=user)).exists()


def blocked_ids(user):
    if not user.is_authenticated:
        return set()
    relationships = Block.objects.filter(Q(blocker=user) | Q(blocked=user)).values_list("blocker_id", "blocked_id")
    return {blocked if blocker == user.pk else blocker for blocker, blocked in relationships}


def local_notification_url(url):
    return (
        url if url.startswith("/") and not url.startswith("//")
        and url_has_allowed_host_and_scheme(url, allowed_hosts=set())
        else ""
    )


def notify(user, text, url=""):
    if user.is_active:
        return Notification.objects.create(user=user, text=text[:255], url=local_notification_url(url))
    return None


def problem_listings(search="", sort="latest"):
    listings = Problem.objects.public().with_reaction_counts().select_related("owner")
    if search:
        listings = listings.filter(
            Q(title__icontains=search) | Q(description__icontains=search)
            | Q(affected_people__icontains=search) | Q(expected_features__icontains=search),
        )
    if sort == "support":
        return listings.order_by("-support_count", "-created_at", "-pk")
    if sort == "shared":
        return listings.order_by("-same_count", "-created_at", "-pk")
    return listings.order_by("-created_at", "-pk")


def save_problem(form, owner):
    problem = form.save(commit=False)
    if problem.pk:
        problem.save(update_fields=[*form.changed_data, "updated_at"])
    else:
        problem.owner = owner
        problem.save()
    return problem


def update_reaction(problem, user, kind, active=None):
    """Set a reaction explicitly or toggle it when called by a website form."""
    criteria = {"problem": problem, "user": user, "kind": kind}
    if active is False:
        ProblemReaction.objects.filter(**criteria).delete()
        return False
    with transaction.atomic():
        reaction, created = ProblemReaction.objects.get_or_create(**criteria)
        if active is None and not created:
            reaction.delete()
            return False
    return True


def problem_proposals(problem, exclusions):
    return (
        problem.proposals.filter(is_hidden=False, creator__is_active=True).exclude(creator_id__in=exclusions)
        .select_related("creator", "product", "product__creator")
    )


def attach_visible_products(proposals):
    product_ids = [proposal.product_id for proposal in proposals if proposal.product_id]
    public_ids = set(Product.objects.public().filter(pk__in=product_ids).values_list("pk", flat=True))
    for proposal in proposals:
        proposal.visible_product = proposal.product if proposal.product_id in public_ids else None


@transaction.atomic
def post_proposal(problem, author, form):
    proposal = form.save(commit=False)
    proposal.problem = problem
    proposal.creator = author
    proposal.save()
    link = f"{problem.get_absolute_url()}#proposal-{proposal.pk}"
    if problem.owner_id != author.pk:
        kind_label = proposal.get_kind_display().lower()
        notify(problem.owner, f"{author.username} posted a {kind_label} on “{problem.title}”.", link)
    if proposal.kind == Proposal.Kind.INVITATION:
        exclusions = blocked_ids(author) | {author.pk, problem.owner_id}
        interested = get_user_model().objects.filter(
            problem_reactions__problem=problem,
            problem_reactions__kind=ProblemReaction.Kind.INTEREST,
            is_active=True,
        ).exclude(pk__in=exclusions)
        Notification.objects.bulk_create(
            [
                Notification(
                    user_id=user_id,
                    text=f"Try {proposal.product.name} and give feedback."[:255],
                    url=link,
                )
                for user_id in interested.values_list("pk", flat=True)
            ],
            batch_size=100,
        )
    return proposal, link


def problem_comments(problem, exclusions):
    return problem.comments.filter(is_hidden=False, author__is_active=True).exclude(author_id__in=exclusions)


def problem_reply_context(problem, exclusions, parent_id, *, composing=True):
    if parent_id is None:
        return None, None
    available = problem_comments(problem, exclusions)
    reply_to = get_object_or_404(available.select_related("author"), pk=parent_id)
    ancestor = reply_to
    depth = 1
    max_depth = ProblemComment.MAX_DEPTH if composing else ProblemComment.MAX_DEPTH + 1
    while ancestor.parent_id:
        depth += 1
        if depth > max_depth:
            raise ValidationError("Reply to an earlier message in this thread.", code="reply_limit")
        ancestor = get_object_or_404(available.only("parent_id"), pk=ancestor.parent_id)
    return reply_to, ancestor


@transaction.atomic
def post_problem_comment(problem, author, body, reply_to=None, root=None):
    comment = ProblemComment.objects.create(problem=problem, parent=reply_to, author=author, body=body)
    root_id = root.pk if root else comment.pk
    link = f"{problem.get_absolute_url()}?thread={root_id}#comment-{comment.pk}"
    recipient = reply_to.author if reply_to else problem.owner
    if recipient != author:
        notify(recipient, f"{author.username} replied in “{problem.title}”.", link)
    return comment, link


def inbox_for(user):
    visible_message = Message.objects.filter(
        conversation_id=OuterRef("pk"), is_hidden=False,
    ).order_by("-created_at", "-pk")
    return (
        Conversation.objects.for_user(user).select_related("participant_low", "participant_high")
        .annotate(latest_message=Subquery(visible_message.values("body")[:1]))
    )


def conversation_messages(thread):
    return thread.entries.filter(is_hidden=False).select_related("sender").order_by("-created_at", "-pk")


def can_message(sender, recipient):
    return sender.pk != recipient.pk and recipient.is_active and not is_blocked(sender, recipient)


def _create_message(thread, sender, recipient, body):
    message = Message.objects.create(conversation=thread, sender=sender, body=body)
    Conversation.objects.filter(pk=thread.pk, last_message_at__lt=message.created_at).update(
        last_message_at=message.created_at,
    )
    thread.last_message_at = message.created_at
    notify(recipient, f"New message from {sender.username}.", thread.get_absolute_url())
    return message


@transaction.atomic
def post_message(thread, sender, body):
    recipient = thread.other_participant(sender)
    if not can_message(sender, recipient):
        raise PermissionDenied("You cannot send messages in this conversation.")
    return _create_message(thread, sender, recipient, body)


@transaction.atomic
def start_conversation(sender, recipient, body, *, kind, product=None):
    if not can_message(sender, recipient):
        raise PermissionDenied("You cannot message this account.")
    low, high = sorted((sender.pk, recipient.pk))
    thread, _ = Conversation.objects.get_or_create(
        participant_low_id=low,
        participant_high_id=high,
        kind=kind,
        product_key=product.pk if product else 0,
        defaults={"product": product, "product_name": product.name[:200] if product else ""},
    )
    return thread, _create_message(thread, sender, recipient, body)


def mark_notification_read(notification):
    if notification.read_at is None:
        Notification.objects.filter(pk=notification.pk, read_at__isnull=True).update(read_at=timezone.now())
        notification.refresh_from_db(fields=["read_at"])
    return notification
