from django.urls import path

from . import accounts

urlpatterns = [
    path("auth/register/", accounts.register, name="register"),
    path("auth/login/", accounts.login, name="login"),
    path("auth/logout/", accounts.logout, name="logout"),
    path("account/", accounts.account, name="account"),
    path("account/password/", accounts.change_password, name="change_password"),
    path("account/creator/", accounts.creator, name="creator"),
    path("account/preferences/", accounts.preferences, name="preferences"),
    path("account/mode/", accounts.mode, name="mode"),
    path("account/sessions/", accounts.sessions, name="sessions"),
    path("account/sessions/<str:kind>/<int:session_id>/", accounts.revoke_session, name="revoke_session"),
    path("profiles/<str:username>/", accounts.profile, name="profile"),
]
