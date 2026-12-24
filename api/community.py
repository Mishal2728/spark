from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone

from community.forms import CommentForm, ProblemForm, ProposalForm
from community.models import Problem, ProblemReaction, Proposal
from community.services import (
    blocked_ids,
    is_blocked,
    is_creator,
    post_problem_comment,
    post_proposal,
    problem_comments,
    problem_listings,
    problem_proposals,
    problem_reply_context,
    save_problem,
    update_reaction,
)
from products.services import product_is_public

from .http import endpoint, error, form_error, json_body, paginate, success


PROBLEM_FIELDS = ProblemForm.Meta.fields
REACTION_COUNTS = {
    "support": "support_count",
    "same": "same_count",
    "interest": "interest_count",
    "solving": "solving_count",
}
MAX_MODEL_ID = (1 << 63) - 1


def public_account(user):
    return {"id": user.pk, "username": user.username}


def valid_id(value):
    return type(value) is int and 0 < value <= MAX_MODEL_ID


def invalid_fields(data, text_fields, id_fields=()):
    invalid = {}
    for key, value in data.items():
        if key in text_fields:
            if not isinstance(value, str):
                invalid[key] = ["Expected a string."]
        elif key in id_fields:
            if value is not None and not valid_id(value):
                invalid[key] = ["Expected a positive integer or null."]
        else:
            invalid[key] = ["Unexpected field."]
    return invalid


def serialize_problem(problem, *, detail=False):
    data = {
        "id": problem.pk,
        "url": reverse("api:problem", args=(problem.pk,)),
        "title": problem.title,
        "description": problem.description,
        "owner": public_account(problem.owner),
        "created_at": problem.created_at,
        "updated_at": problem.updated_at,
        "reaction_counts": {kind: getattr(problem, field) for kind, field in REACTION_COUNTS.items()},
    }
    if detail:
        for field in PROBLEM_FIELDS[2:]:
            data[field] = getattr(problem, field)
    return data


def serialize_proposal(proposal):
    product = proposal.product
    return {
        "id": proposal.pk,
        "problem_id": proposal.problem_id,
        "author": public_account(proposal.creator),
        "kind": proposal.kind,
        "title": proposal.title,
        "body": proposal.body,
        "product": {
            "id": product.pk, "slug": product.slug, "name": product.name,
            "url": reverse("api:product", args=(product.slug,)),
        } if product and product_is_public(product) else None,
        "created_at": proposal.created_at,
    }


def serialize_comment(comment):
    return {
        "id": comment.pk,
        "problem_id": comment.problem_id,
        "parent_id": comment.parent_id,
        "author": public_account(comment.author),
        "body": comment.body,
        "created_at": comment.created_at,
    }


def public_problem(problem_id):
    return get_object_or_404(Problem.objects.public().select_related("owner"), pk=problem_id)


def problem_detail_data(problem_id, user):
    problem = get_object_or_404(problem_listings(), pk=problem_id)
    active = list(problem.reactions.filter(user=user).order_by("kind").values_list("kind", flat=True)) if (
        user.is_authenticated
    ) else []
    return {
        **serialize_problem(problem, detail=True),
        "my_reactions": active,
        "can_interact": user.is_authenticated and not is_blocked(user, problem.owner),
    }


@endpoint("GET", "POST", auth={"POST"}, rate=("problem-create", 8, 60))
def problems(request):
    if request.method in ("GET", "HEAD"):
        search = request.GET.get("q", "").strip()[:120]
        sort = request.GET.get("sort", "latest")
        return success(paginate(request, problem_listings(search, sort), serialize_problem, size=12))

    data = json_body(request)
    if fields := invalid_fields(data, PROBLEM_FIELDS):
        return error("validation_error", "Check your problem details.", fields=fields)
    form = ProblemForm(data)
    if not form.is_valid():
        return form_error(form)
    problem = save_problem(form, request.user)
    response = success(problem_detail_data(problem.pk, request.user), status=201)
    response["Location"] = reverse("api:problem", args=(problem.pk,))
    return response


@endpoint("GET", "PATCH", "DELETE", auth={"PATCH", "DELETE"}, rate=("problem-edit", 15, 60))
def problem_detail(request, problem_id):
    if request.method in ("GET", "HEAD"):
        return success(problem_detail_data(problem_id, request.user))

    owned = Problem.objects.filter(owner=request.user, archived_at__isnull=True)
    if request.method == "DELETE":
        changed = owned.filter(pk=problem_id).update(archived_at=timezone.now())
        if not changed:
            raise Http404
        return success({"id": problem_id, "archived": True})

    problem = get_object_or_404(owned, pk=problem_id, is_hidden=False)
    data = json_body(request)
    if fields := invalid_fields(data, PROBLEM_FIELDS):
        return error("validation_error", "Check your problem details.", fields=fields)
    values = {field: getattr(problem, field) for field in PROBLEM_FIELDS}
    form = ProblemForm({**values, **data}, instance=problem)
    if not form.is_valid():
        return form_error(form)
    save_problem(form, request.user)
    return success(problem_detail_data(problem_id, request.user))


@endpoint("PUT", "DELETE", auth="required", rate=("problem-react", 30, 60))
def problem_reaction(request, problem_id, kind):
    if kind not in ProblemReaction.Kind.values:
        raise Http404
    problem = public_problem(problem_id)
    if is_blocked(request.user, problem.owner):
        return error("forbidden", "You cannot interact with this problem.", status=403)
    if kind == ProblemReaction.Kind.SOLVING and not is_creator(request.user):
        return error("creator_required", "Set up a creator profile to express interest in solving problems.", status=403)
    active = update_reaction(problem, request.user, kind, active=request.method == "PUT")
    return success({"kind": kind, "active": active})


@endpoint("GET", "POST", auth={"POST"}, rate=("problem-proposal", 6, 60))
def proposals(request, problem_id):
    problem = public_problem(problem_id)
    if request.method in ("GET", "HEAD"):
        return success(paginate(
            request, problem_proposals(problem, blocked_ids(request.user)), serialize_proposal, size=8,
        ))
    if is_blocked(request.user, problem.owner):
        return error("forbidden", "You cannot post a proposal for this problem.", status=403)

    data = json_body(request)
    if fields := invalid_fields(data, ("kind", "title", "body"), ("product_id",)):
        return error("validation_error", "Check your proposal details.", fields=fields)

    creator = is_creator(request.user)
    kind = data.get("kind", Proposal.Kind.SOLUTION)
    if not creator and kind in (Proposal.Kind.PROGRESS, Proposal.Kind.INVITATION):
        return error("creator_required", "Set up a creator profile to post progress or testing invitations.", status=403)
    data = {**data, "kind": kind}
    if "product_id" in data:
        data["product"] = data.pop("product_id")
    form = ProposalForm(data, author=request.user, can_publish=creator)
    if not form.is_valid():
        return form_error(form)
    proposal, _ = post_proposal(problem, request.user, form)
    return success(serialize_proposal(proposal), status=201)


def query_comment_parent(request):
    raw = request.GET.get("parent_id")
    if raw is None:
        return None
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 19 or not valid_id(int(raw)):
        raise Http404
    return int(raw)


@endpoint("GET", "POST", auth={"POST"}, rate=("problem-discuss", 15, 60))
def comments(request, problem_id):
    problem = public_problem(problem_id)
    exclusions = blocked_ids(request.user)

    if request.method in ("GET", "HEAD"):
        try:
            parent, _ = problem_reply_context(problem, exclusions, query_comment_parent(request), composing=False)
        except ValidationError as exc:
            raise Http404 from exc
        listing = problem_comments(problem, exclusions).filter(parent=parent).select_related("author")
        return success(paginate(request, listing, serialize_comment, size=20))

    if problem.owner_id in exclusions:
        return error("forbidden", "You cannot comment on this problem.", status=403)
    data = json_body(request)
    if fields := invalid_fields(data, ("body",), ("parent_id",)):
        return error("validation_error", "Check your comment.", fields=fields)
    try:
        reply_to, ancestor = problem_reply_context(problem, exclusions, data.get("parent_id"))
    except ValidationError as exc:
        return error("reply_limit", exc.message, status=403)
    form = CommentForm(data)
    if not form.is_valid():
        return form_error(form)
    comment, _ = post_problem_comment(problem, request.user, form.cleaned_data["body"], reply_to, ancestor)
    return success(serialize_comment(comment), status=201)
