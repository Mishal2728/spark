from django.urls import path

from . import views

app_name = "community"

urlpatterns = [
    path("problems/", views.problems, name="problems"),
    path("problems/new/", views.problem_create, name="problem_create"),
    path("problems/<int:pk>/", views.problem_detail, name="problem_detail"),
    path("problems/<int:pk>/edit/", views.problem_edit, name="problem_edit"),
    path("problems/<int:pk>/archive/", views.problem_archive, name="problem_archive"),
    path("problems/<int:pk>/react/<slug:kind>/", views.problem_react, name="problem_react"),
    path("problems/<int:pk>/propose/", views.proposal_create, name="proposal_create"),
    path("problems/<int:pk>/discuss/", views.problem_discuss, name="problem_discuss"),
    path("problems/<int:pk>/discuss/<int:parent>/", views.problem_discuss, name="problem_reply"),
    path("messages/", views.inbox, name="inbox"),
    path("messages/<int:pk>/", views.conversation, name="conversation"),
    path("messages/contact/<str:username>/", views.contact, name="contact"),
    path("notifications/", views.notifications, name="notifications"),
    path("notifications/<int:pk>/read/", views.notification_read, name="notification_read"),
    path("notifications/read-all/", views.notifications_read_all, name="notifications_read_all"),
]
