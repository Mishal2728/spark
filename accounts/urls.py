from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("join/", views.register, name="register"),
    path("sign-in/", views.SignIn.as_view(), name="login"),
    path("sign-out/", views.sign_out, name="logout"),
    path("welcome/", views.welcome, name="welcome"),
    path("creator/setup/", views.creator_setup, name="creator_setup"),
    path("mode/<str:mode>/", views.switch_mode, name="switch_mode"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("creator/", views.creator_dashboard, name="creator_dashboard"),
    path("library/", views.library, name="library"),
    path("people/<str:username>/", views.profile, name="profile"),
    path("people/<str:username>/follow/", views.follow_creator, name="follow_creator"),
    path("people/<str:username>/block/", views.block, name="block_user"),
    path("settings/", views.settings, name="settings"),
    path("settings/password/", views.change_password, name="change_password"),
    path("settings/sessions/", views.sessions, name="sessions"),
    path("theme/", views.set_theme, name="set_theme"),
    path("settings/appearance/", views.appearance, name="appearance"),
    path("settings/blocked/", views.blocked, name="blocked"),
    path("settings/delete/", views.delete_account, name="delete_account"),
    path("report/<str:kind>/<int:pk>/", views.report, name="report"),
]
