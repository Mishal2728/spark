from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import Resolver404, resolve, reverse
from django.utils import timezone

from community.forms import MessageForm
from community.models import Conversation, Notification
from community.services import (
    blocked_ids,
    can_message,
    conversation_messages,
    inbox_for,
    local_notification_url,
    mark_notification_read,
    post_message,
    start_conversation,
)
from products.models import Product

from .community import invalid_fields, public_account
from .http import endpoint, error, form_error, json_body, paginate, success


NOTIFICATION_TARGETS = {
    "community:problem_detail": ("problem", "pk"),
    "community:conversation": ("conversation", "pk"),
    "products:detail": ("product", "slug"),
    "validation:thread": ("contribution-thread", "entry_id"),
    "validation:feedback_thread": ("feedback-thread", "entry_id"),
}


def serialize_conversation(thread, user, excluded):
    counterpart = thread.other_participant(user)
    return {
        "id": thread.pk,
        "url": reverse("api:conversation", args=(thread.pk,)),
        "messages_url": reverse("api:conversation-messages", args=(thread.pk,)),
        "kind": thread.kind,
        "subject": thread.subject,
        "counterpart": public_account(counterpart),
        "can_reply": counterpart.is_active and counterpart.pk not in excluded,
        "product_name": thread.product_name,
        "latest_message_preview": (getattr(thread, "latest_message", None) or "")[:240],
        "last_message_at": thread.last_message_at,
    }


def serialize_message(message):
    return {
        "id": message.pk,
        "conversation_id": message.conversation_id,
        "sender": public_account(message.sender),
        "body": message.body,
        "created_at": message.created_at,
    }


def notification_target(web_url):
    if not web_url:
        return None
    parts = urlsplit(web_url)
    try:
        match = resolve(parts.path)
    except Resolver404:
        return None
    route = NOTIFICATION_TARGETS.get(match.view_name)
    if route is None:
        return None
    name, key = route
    return {"url": reverse(f"api:{name}", args=(match.kwargs[key],)), "fragment": parts.fragment}


def serialize_notification(notification):
    web_url = local_notification_url(notification.url)
    return {
        "id": notification.pk,
        "text": notification.text,
        "url": web_url,
        "target": notification_target(web_url),
        "created_at": notification.created_at,
        "read_at": notification.read_at,
    }


def own_conversation(conversation_id, user):
    return get_object_or_404(
        Conversation.objects.for_user(user).select_related("participant_low", "participant_high"),
        pk=conversation_id,
    )


@endpoint("GET", "POST", auth="required", rate=("message-start", 10, 60))
def conversations(request):
    user = request.user
    if request.method in ("GET", "HEAD"):
        kind = request.GET.get("kind")
        inbox = inbox_for(user)
        if kind in Conversation.Kind.values:
            inbox = inbox.filter(kind=kind)
        excluded = blocked_ids(user)
        return success(paginate(
            request, inbox, lambda thread: serialize_conversation(thread, user, excluded), size=18,
        ))

    data = json_body(request)
    if fields := invalid_fields(data, ("recipient", "kind", "body"), ("product_id",)):
        return error("validation_error", "Check your message details.", fields=fields)
    recipient_name = data.get("recipient", "").strip()
    if not recipient_name:
        return error("validation_error", "Choose a recipient.", fields={"recipient": ["This field is required."]})
    recipient = get_object_or_404(get_user_model(), username=recipient_name, is_active=True)
    if not can_message(user, recipient):
        return error("forbidden", "You cannot message this account.", status=403)

    kind = data.get("kind", Conversation.Kind.GENERAL)
    if kind not in Conversation.Kind.values:
        raise Http404
    product_id = data.get("product_id")
    product = None
    if product_id is not None:
        product = get_object_or_404(Product.objects.public(), pk=product_id, creator=recipient)
        if not product.available_for(kind):
            return error("inquiry_unavailable", "The creator is not accepting this type of inquiry.", status=403)
    elif kind != Conversation.Kind.GENERAL:
        raise Http404
    form = MessageForm(data)
    if not form.is_valid():
        return form_error(form)
    thread, message = start_conversation(user, recipient, form.cleaned_data["body"], kind=kind, product=product)
    thread.latest_message = message.body
    response = success({
        "conversation": serialize_conversation(thread, user, set()),
        "message": serialize_message(message),
    }, status=201)
    response["Location"] = reverse("api:conversation", args=(thread.pk,))
    return response


@endpoint("GET", auth="required")
def conversation(request, conversation_id):
    user = request.user
    thread = get_object_or_404(inbox_for(user), pk=conversation_id)
    return success(serialize_conversation(thread, user, blocked_ids(user)))


@endpoint("GET", "POST", auth="required", rate=("message-reply", 18, 60))
def messages(request, conversation_id):
    thread = own_conversation(conversation_id, request.user)
    if request.method in ("GET", "HEAD"):
        return success(paginate(request, conversation_messages(thread), serialize_message, size=30))

    if not can_message(request.user, thread.other_participant(request.user)):
        return error("forbidden", "You cannot send messages in this conversation.", status=403)
    data = json_body(request)
    if fields := invalid_fields(data, ("body",)):
        return error("validation_error", "Check your message.", fields=fields)
    form = MessageForm(data)
    if not form.is_valid():
        return form_error(form)
    message = post_message(thread, request.user, form.cleaned_data["body"])
    return success(serialize_message(message), status=201)


@endpoint("GET", auth="required")
def notifications(request):
    listing = Notification.objects.filter(user=request.user)
    unread = listing.filter(read_at__isnull=True)
    if request.GET.get("show") == "unread":
        listing = unread
    page = paginate(request, listing, serialize_notification)
    return success({**page, "unread_count": unread.count()})


@endpoint("POST", auth="required", rate=("notifications-read", 60, 60))
def notification_read(request, notification_id):
    notification = get_object_or_404(Notification, pk=notification_id, user=request.user)
    return success(serialize_notification(mark_notification_read(notification)))


@endpoint("POST", auth="required", rate=("notifications-read-all", 10, 60))
def notifications_read_all(request):
    updated = Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
    return success({"marked_read": updated})
