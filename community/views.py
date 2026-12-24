from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from accounts.security import rate_limit
from products.models import Product
from .forms import CommentForm, MessageForm, ProblemForm, ProposalForm
from .models import Conversation, Notification, Problem, ProblemComment, ProblemReaction, Proposal
from .services import (
    attach_visible_products, blocked_ids, can_message, conversation_messages, inbox_for, is_blocked,
    is_creator, local_notification_url, mark_notification_read, post_message, post_problem_comment,
    post_proposal, problem_comments, problem_listings, problem_proposals, problem_reply_context,
    save_problem, start_conversation, update_reaction,
)


def _forbidden(request, title, detail, back_to):
    return render(request, "community/forbidden.html", {
        "title": title, "detail": detail, "back_to": back_to,
    }, status=403)


@require_safe
def problems(request):
    search = request.GET.get("q", "").strip()[:120]
    sort = request.GET.get("sort", "latest")
    listings = problem_listings(search, sort)
    return render(request, "community/problems.html", {
        "indexable": True,
        "page": Paginator(listings, 12).get_page(request.GET.get("page")),
        "search": search,
        "sort": sort,
    })


def _threads_for(problem, exclusions, page_number, focus):
    comments = problem_comments(problem, exclusions).select_related("author")
    threads = comments.filter(parent__isnull=True).order_by("-created_at", "-pk")
    if focus:
        threads = threads.filter(pk=focus) if focus.isascii() and focus.isdecimal() and len(focus) <= 19 else threads.none()
    page = Paginator(threads, 10).get_page(page_number)
    roots = list(page.object_list)
    level = roots
    for depth in range(1, ProblemComment.MAX_DEPTH + 1):
        by_parent = {comment.pk: comment for comment in level}
        for comment in level:
            comment.thread_replies = []
            comment.allow_reply = True
        level = list(comments.filter(parent_id__in=by_parent)) if by_parent else []
        for reply in level:
            reply.allow_reply = depth < ProblemComment.MAX_DEPTH
            reply.thread_replies = []
            by_parent[reply.parent_id].thread_replies.append(reply)
    page.object_list = roots
    return page


@require_safe
def problem_detail(request, pk):
    problem = get_object_or_404(Problem.objects.public().with_reaction_counts().select_related("owner"), pk=pk)
    exclusions = blocked_ids(request.user)
    proposal_page = Paginator(problem_proposals(problem, exclusions), 8).get_page(request.GET.get("proposals"))
    attach_visible_products(proposal_page.object_list)

    active = set()
    if request.user.is_authenticated:
        active = set(problem.reactions.filter(user=request.user).values_list("kind", flat=True))
    creator = is_creator(request.user)
    reactions = [
        (ProblemReaction.Kind.SUPPORT, problem.support_count),
        (ProblemReaction.Kind.SAME, problem.same_count),
        (ProblemReaction.Kind.INTEREST, problem.interest_count),
        (ProblemReaction.Kind.SOLVING, problem.solving_count),
    ]
    return render(request, "community/problem_detail.html", {
        "indexable": True, "page_description": problem.description,
        "problem": problem,
        "reactions": [
            {"kind": kind, "label": kind.label, "count": count, "active": kind in active}
            for kind, count in reactions if kind != ProblemReaction.Kind.SOLVING or creator or count
        ],
        "creator": creator,
        "can_interact": problem.owner_id not in exclusions,
        "thread_page": _threads_for(
            problem, exclusions, request.GET.get("discussion"), request.GET.get("thread"),
        ),
        "proposal_page": proposal_page,
    })


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("problem-create", maximum=8, seconds=60)
def problem_create(request):
    form = ProblemForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        problem = save_problem(form, request.user)
        messages.success(request, "Problem posted.")
        return redirect(problem)
    return render(request, "community/problem_form.html", {"form": form})


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("problem-edit", maximum=15, seconds=60)
def problem_edit(request, pk):
    problem = get_object_or_404(
        Problem.objects.filter(owner=request.user, is_hidden=False, archived_at__isnull=True), pk=pk,
    )
    form = ProblemForm(request.POST if request.method == "POST" else None, instance=problem)
    if request.method == "POST" and form.is_valid():
        save_problem(form, request.user)
        messages.success(request, "Problem updated.")
        return redirect(problem)
    return render(request, "community/problem_form.html", {"form": form, "problem": problem})


@login_required
@require_POST
def problem_archive(request, pk):
    problem = get_object_or_404(Problem.objects.filter(owner=request.user, archived_at__isnull=True), pk=pk)
    problem.archived_at = timezone.now()
    problem.save(update_fields=["archived_at"])
    messages.success(request, "Problem archived.")
    return redirect("community:problems")


@login_required
@require_POST
@rate_limit("problem-react", maximum=30, seconds=60)
def problem_react(request, pk, kind):
    problem = get_object_or_404(Problem.objects.public().select_related("owner"), pk=pk)
    if kind not in ProblemReaction.Kind.values:
        raise Http404
    if is_blocked(request.user, problem.owner):
        return _forbidden(request, "This action is unavailable", "You cannot interact with this problem.", problem.get_absolute_url())
    if kind == ProblemReaction.Kind.SOLVING and not is_creator(request.user):
        return _forbidden(request, "Set up a creator profile", "Use a creator profile to express interest in solving this problem.", reverse("creator_setup"))
    update_reaction(problem, request.user, kind)
    return redirect(problem)


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("problem-proposal", maximum=6, seconds=60)
def proposal_create(request, pk):
    problem = get_object_or_404(Problem.objects.public().select_related("owner"), pk=pk)
    creator = is_creator(request.user)
    if is_blocked(request.user, problem.owner):
        return _forbidden(request, "Proposals are unavailable", "You cannot post a proposal for this problem.", problem.get_absolute_url())
    if request.method == "POST" and not creator and request.POST.get("kind") in (Proposal.Kind.PROGRESS, Proposal.Kind.INVITATION):
        return _forbidden(request, "Set up a creator profile", "Use a creator profile to post progress or invite testers.", reverse("creator_setup"))
    form = ProposalForm(
        request.POST if request.method == "POST" else None, author=request.user, can_publish=creator,
        initial={"kind": Proposal.Kind.SOLUTION},
    )
    if request.method == "POST" and form.is_valid():
        _, link = post_proposal(problem, request.user, form)
        messages.success(request, "Posted to the problem.")
        return redirect(link)
    return render(request, "community/proposal_form.html", {"problem": problem, "form": form, "creator": creator})


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("problem-discuss", maximum=15, seconds=60)
def problem_discuss(request, pk, parent=None):
    problem = get_object_or_404(Problem.objects.public().select_related("owner"), pk=pk)
    exclusions = blocked_ids(request.user)
    if problem.owner_id in exclusions:
        return _forbidden(request, "Discussion is unavailable", "You cannot comment on this problem.", problem.get_absolute_url())
    try:
        reply_to, ancestor = problem_reply_context(problem, exclusions, parent)
    except ValidationError as error:
        return _forbidden(request, "This thread is at its reply limit", error.message, problem.get_absolute_url())
    form = CommentForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        _, link = post_problem_comment(problem, request.user, form.cleaned_data["body"], reply_to, ancestor)
        messages.success(request, "Reply posted." if reply_to else "Comment posted.")
        return redirect(link)
    return render(request, "community/discuss_form.html", {
        "problem": problem, "reply_to": reply_to, "form": form,
    })


@login_required
@require_safe
def inbox(request):
    kind = request.GET.get("kind", "")
    threads = inbox_for(request.user)
    if kind in Conversation.Kind.values:
        threads = threads.filter(kind=kind)
    page = Paginator(threads, 18).get_page(request.GET.get("page"))
    for thread in page.object_list:
        thread.counterpart = thread.other_participant(request.user)
    return render(request, "community/inbox.html", {
        "page": page,
        "kind": kind,
        "kinds": Conversation.Kind.choices,
    })


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("message-reply", maximum=18, seconds=60)
def conversation(request, pk):
    thread = get_object_or_404(
        Conversation.objects.for_user(request.user).select_related("participant_low", "participant_high", "product"),
        pk=pk,
    )
    counterpart = thread.other_participant(request.user)
    can_reply = can_message(request.user, counterpart)
    form = MessageForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if not can_reply:
            return _forbidden(request, "Replies are unavailable", "You cannot send messages in this conversation.", thread.get_absolute_url())
        if form.is_valid():
            post_message(thread, request.user, form.cleaned_data["body"])
            messages.success(request, "Message sent.")
            return redirect(thread)
    entries = conversation_messages(thread)
    page = Paginator(entries, 30).get_page(request.GET.get("page"))
    page.object_list = list(reversed(page.object_list))
    recent_threads = list(inbox_for(request.user)[:12])
    for item in recent_threads:
        item.counterpart = item.other_participant(request.user)
    return render(request, "community/conversation.html", {
        "thread": thread, "counterpart": counterpart, "page": page, "can_reply": can_reply, "form": form,
        "recent_threads": recent_threads,
    })


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("message-start", maximum=10, seconds=60)
def contact(request, username):
    recipient = get_object_or_404(get_user_model(), username=username, is_active=True)
    if not can_message(request.user, recipient):
        return _forbidden(request, "Messaging is unavailable", "You cannot message this account.", reverse("community:inbox"))

    kind = request.GET.get("kind") or Conversation.Kind.GENERAL
    if kind not in Conversation.Kind.values:
        raise Http404
    product = None
    product_param = request.GET.get("product")
    if product_param is not None:
        if not product_param.isascii() or not product_param.isdecimal() or len(product_param) > 19:
            raise Http404
        product = get_object_or_404(Product.objects.public(), pk=int(product_param), creator=recipient)
        if kind != Conversation.Kind.GENERAL and not product.available_for(kind):
            return _forbidden(request, "This inquiry is unavailable", "The creator is not accepting this type of inquiry.", product.get_absolute_url())
    elif kind != Conversation.Kind.GENERAL:
        raise Http404

    form = MessageForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        thread, _ = start_conversation(
            request.user, recipient, form.cleaned_data["body"], kind=kind, product=product,
        )
        messages.success(request, "Message sent.")
        return redirect(thread)
    return render(request, "community/contact.html", {
        "recipient": recipient, "product": product, "kind_label": Conversation.Kind(kind).label, "form": form,
    })


@login_required
@require_safe
def notifications(request):
    unread_only = request.GET.get("show") == "unread"
    all_notifications = Notification.objects.filter(user=request.user)
    unread = all_notifications.filter(read_at__isnull=True)
    page = Paginator(unread if unread_only else all_notifications, 20).get_page(request.GET.get("page"))
    return render(request, "community/notifications.html", {
        "page": page, "unread_only": unread_only, "unread_count": unread.count(),
    })


@login_required
@require_POST
def notification_read(request, pk):
    notification = get_object_or_404(Notification, pk=pk, user=request.user)
    mark_notification_read(notification)
    return redirect(local_notification_url(notification.url) or reverse("community:notifications"))


@login_required
@require_POST
def notifications_read_all(request):
    Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
    return redirect("community:notifications")
