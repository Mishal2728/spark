from django.urls import path

from . import community, inbox


urlpatterns = [
    path("problems/", community.problems, name="problems"),
    path("problems/<int:problem_id>/", community.problem_detail, name="problem"),
    path("problems/<int:problem_id>/reactions/<slug:kind>/", community.problem_reaction, name="problem-reaction"),
    path("problems/<int:problem_id>/proposals/", community.proposals, name="problem-proposals"),
    path("problems/<int:problem_id>/comments/", community.comments, name="problem-comments"),
    path("conversations/", inbox.conversations, name="conversations"),
    path("conversations/<int:conversation_id>/", inbox.conversation, name="conversation"),
    path("conversations/<int:conversation_id>/messages/", inbox.messages, name="conversation-messages"),
    path("notifications/", inbox.notifications, name="notifications"),
    path("notifications/read-all/", inbox.notifications_read_all, name="notifications-read-all"),
    path("notifications/<int:notification_id>/read/", inbox.notification_read, name="notification-read"),
]
