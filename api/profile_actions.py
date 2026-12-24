from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404

from accounts.forms import ReportForm
from accounts.models import Block, CreatorFollow
from accounts.services import record_report, report_target, set_account_blocked, set_creator_following

from .http import ApiProblem, endpoint, form_error, json_body, paginate, success


@endpoint("PUT", "DELETE", auth="required", rate=("api-follow-creator", 30, 60))
def follow(request, username):
    member = get_object_or_404(get_user_model(), username=username, is_active=True, profile__is_creator=True)
    following = request.method == "PUT"
    set_creator_following(request.user, member, following)
    return success({"following": following})


@endpoint("PUT", "DELETE", auth="required", rate=("api-block-account", 20, 60))
def block(request, username):
    member = get_object_or_404(get_user_model(), username=username)
    blocked = request.method == "PUT"
    set_account_blocked(request.user, member, blocked)
    return success({"blocked": blocked})


@endpoint("GET", auth="required")
def blocked_accounts(request):
    blocked = Block.objects.filter(blocker=request.user).select_related("blocked", "blocked__profile")
    return success(paginate(request, blocked.order_by("-created_at"), lambda item: {
        "username": item.blocked.username,
        "display_name": item.blocked.profile.name,
        "blocked_at": item.created_at,
    }))


@endpoint("GET", auth="required")
def followed_creators(request):
    following = CreatorFollow.objects.filter(follower=request.user, creator__is_active=True)
    following = following.select_related("creator", "creator__profile").order_by("-created_at")
    return success(paginate(request, following, lambda item: {
        "username": item.creator.username,
        "display_name": item.creator.profile.name,
        "followed_at": item.created_at,
    }))


@endpoint("POST", auth="required", rate=("api-report", 10, 60))
def report(request, kind, pk):
    target = report_target(kind, pk, request.user)
    body = json_body(request)
    if any(not isinstance(body[field], str) for field in ("reason", "detail") if field in body):
        raise ApiProblem("validation_error", "The reason and details must be text.")
    form = ReportForm(body)
    if not form.is_valid():
        return form_error(form)
    item, created = record_report(request.user, kind, target, form.cleaned_data)
    return success({"id": item.pk, "status": item.status}, status=201 if created else 200)
