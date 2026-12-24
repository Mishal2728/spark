from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404

from community.models import Message, Problem, ProblemComment, Proposal
from products.models import Product
from validation.models import Contribution, Feedback, Reply

from .models import Block, CreatorFollow, Report


def _between(user, member, from_field, to_field):
    return Q(**{from_field: user, to_field: member}) | Q(**{from_field: member, to_field: user})


def set_creator_following(user, member, following):
    if member == user:
        raise PermissionDenied
    with transaction.atomic():
        if Block.objects.filter(_between(user, member, "blocker", "blocked")).exists():
            raise PermissionDenied
        if following:
            CreatorFollow.objects.get_or_create(follower=user, creator=member)
        else:
            CreatorFollow.objects.filter(follower=user, creator=member).delete()


def set_account_blocked(user, member, blocked):
    if member == user:
        raise PermissionDenied
    if not blocked:
        Block.objects.filter(blocker=user, blocked=member).delete()
        return
    with transaction.atomic():
        Block.objects.get_or_create(blocker=user, blocked=member)
        CreatorFollow.objects.filter(_between(user, member, "follower", "creator")).delete()


def report_target(kind, pk, user):
    targets = {
        Report.Kind.PRODUCT: Product.objects.public(),
        Report.Kind.USER: get_user_model().objects.filter(is_active=True).exclude(pk=user.pk),
        Report.Kind.PROBLEM: Problem.objects.public(),
        Report.Kind.PROPOSAL: Proposal.objects.filter(
            is_hidden=False, problem__in=Problem.objects.public(), creator__is_active=True,
        ),
        Report.Kind.PROBLEM_COMMENT: ProblemComment.objects.filter(
            is_hidden=False, problem__in=Problem.objects.public(), author__is_active=True,
        ),
        Report.Kind.MESSAGE: Message.objects.filter(
            Q(conversation__participant_low=user) | Q(conversation__participant_high=user), is_hidden=False,
        ),
        Report.Kind.REVIEW: Contribution.objects.public().filter(kind=Contribution.Kind.REVIEW),
        Report.Kind.DISCUSSION: Contribution.objects.public().filter(kind=Contribution.Kind.DISCUSSION),
        Report.Kind.SUGGESTION: Contribution.objects.public().filter(kind__in=Contribution.SUGGESTION_KINDS),
        Report.Kind.FEEDBACK: Feedback.objects.public(),
        Report.Kind.COMMENT: Reply.objects.filter(is_visible=True, author__is_active=True).filter(
            Q(contribution__in=Contribution.objects.public()) | Q(feedback__in=Feedback.objects.public()),
        ),
    }
    if kind not in targets:
        raise Http404
    return get_object_or_404(targets[kind], pk=pk)


def record_report(user, kind, target, fields):
    return Report.objects.get_or_create(
        reporter=user,
        content_type=ContentType.objects.get_for_model(target),
        object_id=target.pk,
        status=Report.Status.OPEN,
        defaults={"kind": kind, **fields},
    )
