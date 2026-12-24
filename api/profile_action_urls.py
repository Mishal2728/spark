from django.urls import path

from . import profile_actions

urlpatterns = [
    path("profiles/<str:username>/follow/", profile_actions.follow, name="profile-follow"),
    path("profiles/<str:username>/block/", profile_actions.block, name="profile-block"),
    path("account/blocked/", profile_actions.blocked_accounts, name="blocked-accounts"),
    path("account/followed-creators/", profile_actions.followed_creators, name="followed-creators"),
    path("reports/<slug:kind>/<int:pk>/", profile_actions.report, name="report"),
]
