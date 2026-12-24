from django.contrib.auth import authenticate, get_user_model
from django.conf import settings
from django.contrib.sessions.models import Session
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts import firebase
from accounts.forms import (
    PasswordChangeForm,
    AppearanceForm,
    ConfirmDeleteForm,
    CreatorOnboardingForm,
    ProfileForm,
    PublicOnboardingForm,
    RegistrationForm,
    UsernameForm,
)
from accounts.models import AccountSession

from .auth import issue_token
from .http import ApiProblem, endpoint, error, form_error, json_body, paginate, success
from .models import AccessToken

User = get_user_model()


def body_fields(request, **types):
    data = json_body(request)
    errors = {}
    for key, value in data.items():
        if key not in types:
            errors[key] = [{"code": "unknown_field", "message": "This field is not accepted."}]
        elif type(value) is not types[key] or (types[key] is str and len(value) > 4096):
            errors[key] = [{"code": "invalid", "message": "Enter a value of the expected type and length."}]
    if errors:
        raise ApiProblem("validation_error", "Check the marked fields.", fields=errors)
    return data


def public_profile(user):
    profile = user.profile
    return {
        "id": user.pk,
        "username": user.username,
        "name": profile.name,
        "bio": profile.bio,
        "is_creator": profile.is_creator,
    }


def account_data(token):
    user = token.user
    profile = user.profile
    return {
        **public_profile(user),
        "display_name": profile.display_name,
        "appearance": profile.appearance,
        "interests": list(profile.interests.order_by("pk").values_list("pk", flat=True)),
        "onboarded": profile.public_onboarded,
        "mode": token.mode if profile.is_creator else AccessToken.Mode.PUBLIC,
    }


def auth_result(secret, token, status=200):
    return success({
        "access_token": secret,
        "token_type": "Bearer",
        "expires_at": token.expires_at,
        "account": account_data(token),
    }, status=status)


def browser_sessions(user):
    keys = AccountSession.objects.filter(user=user)
    sessions = Session.objects.filter(session_key__in=keys.values("session_key"))
    return keys, sessions


def revoke_browser_sessions(user):
    keys, sessions = browser_sessions(user)
    sessions.delete()
    keys.delete()


@endpoint("POST", auth="none", rate=("registration", 6, 60))
def register(request):
    data = body_fields(request, username=str, email=str, password=str, password_confirmation=str)
    form = RegistrationForm({
        "email": data.get("email"),
        "username": data.get("username"),
        "password1": data.get("password"),
        "password2": data.get("password_confirmation", data.get("password")),
    })
    if not form.is_valid():
        return form_error(form)
    try:
        with transaction.atomic():
            user = form.save()
            secret, token = issue_token(user)
    except firebase.FirebaseError as exc:
        form.add_error(None, str(exc))
        return form_error(form)
    except IntegrityError:
        form.add_error("username", "This username is already in use.")
        return form_error(form)
    return auth_result(secret, token, status=201)


@endpoint("POST", auth="none", rate=("sign-in", 12, 60))
def login(request):
    data = body_fields(request, username=str, email=str, password=str)
    if settings.FIREBASE_CONFIG and "email" in data:
        if not data["email"].strip() or not data.get("password"):
            return error("invalid_credentials", "Enter your email and password.", status=401)
        try:
            user = firebase.sign_in(data["email"], data["password"])
        except firebase.InvalidCredentials:
            return error("invalid_credentials", "Check your email and password.", status=401)
    else:
        user = authenticate(request, username=data.get("username", "").strip(), password=data.get("password", ""))
    if user is None:
        return error("invalid_credentials", "Check your username and password.", status=401)
    secret, token = issue_token(user)
    return auth_result(secret, token)


@endpoint("POST", auth="required")
def logout(request):
    request.api_token.delete()
    return success({"signed_out": True})


@endpoint("GET", "PATCH", "DELETE", auth="required", rate=("api-account", 12, 60))
def account(request):
    user = request.user
    if request.method == "GET":
        return success(account_data(request.api_token))
    if request.method == "DELETE":
        form = ConfirmDeleteForm(user, body_fields(request, password=str, confirm=bool))
        if not form.is_valid():
            return form_error(form)
        with transaction.atomic():
            form.delete_remote()
            revoke_browser_sessions(user)
            user.delete()
        return success({"deleted": True})

    data = body_fields(request, username=str, display_name=str, bio=str)
    profile = user.profile
    username_form = None
    if "username" in data:
        username_form = UsernameForm({"username": data["username"]}, instance=user)
    form = ProfileForm({
        "display_name": data.get("display_name", profile.display_name),
        "bio": data.get("bio", profile.bio),
        "interests": list(profile.interests.values_list("pk", flat=True)),
    }, instance=profile)
    if not form.is_valid() or (username_form is not None and not username_form.is_valid()):
        return form_error(form, username_form) if username_form is not None else form_error(form)
    try:
        with transaction.atomic():
            if username_form is not None:
                username_form.save()
            form.save()
    except IntegrityError:
        if username_form is None:
            raise
        username_form.add_error("username", "This username is already in use.")
        return form_error(username_form)
    return success(account_data(request.api_token))


@endpoint("POST", auth="required", rate=("password", 8, 60))
def change_password(request):
    data = body_fields(request, old_password=str, new_password=str, new_password_confirmation=str)
    user = request.user
    form = PasswordChangeForm(user, {
        "old_password": data.get("old_password"),
        "new_password1": data.get("new_password"),
        "new_password2": data.get("new_password_confirmation", data.get("new_password")),
    })
    if not form.is_valid():
        return form_error(form)
    with transaction.atomic():
        form.save()
        user.api_tokens.all().delete()
        revoke_browser_sessions(user)
        secret, token = issue_token(user)
        token.mode = request.api_token.mode
        token.save(update_fields=["mode"])
    return auth_result(secret, token)


@endpoint("POST", auth="required", rate=("api-creator", 8, 60))
def creator(request):
    profile = request.user.profile
    token = request.api_token
    if profile.is_creator:
        return success(account_data(token))
    form = CreatorOnboardingForm(body_fields(request, display_name=str, bio=str), instance=profile)
    if not form.is_valid():
        return form_error(form)
    with transaction.atomic():
        profile = form.save(commit=False)
        profile.is_creator = True
        profile.save(update_fields=["is_creator", "display_name", "bio"])
        token.mode = AccessToken.Mode.CREATOR
        token.save(update_fields=["mode"])
    return success(account_data(token), status=201)


@endpoint("GET", "PATCH", auth="required", rate=("api-preferences", 20, 60))
def preferences(request):
    token = request.api_token
    if request.method == "GET":
        return success(account_data(token))
    data = body_fields(request, appearance=str, interests=list, onboarded=bool)
    interests = data.get("interests")
    if interests is not None and (len(interests) > 100 or any(type(pk) is not int or pk < 1 for pk in interests)):
        raise ApiProblem("validation_error", "Check the marked fields.", fields={
            "interests": [{"code": "invalid", "message": "Provide a list of positive category IDs."}],
        })
    profile = request.user.profile
    appearance_form = AppearanceForm({"appearance": data.get("appearance", profile.appearance)}, instance=profile)
    interest_form = PublicOnboardingForm({
        "interests": interests if interests is not None else list(profile.interests.values_list("pk", flat=True))
    }, instance=profile)
    if not appearance_form.is_valid() or not interest_form.is_valid():
        return form_error(appearance_form, interest_form)
    with transaction.atomic():
        appearance_form.save()
        interest_form.save()
        if "onboarded" in data:
            profile.public_onboarded = data["onboarded"]
            profile.save(update_fields=["public_onboarded"])
    return success(account_data(token))


@endpoint("PATCH", auth="required", rate=("api-mode", 20, 60))
def mode(request):
    selected = body_fields(request, mode=str).get("mode")
    if selected not in AccessToken.Mode.values:
        raise ApiProblem("validation_error", "Select public or creator mode.", fields={
            "mode": [{"code": "invalid_choice", "message": "Select public or creator."}],
        })
    if selected == AccessToken.Mode.CREATOR and not request.user.profile.is_creator:
        return error("creator_setup_required", "Set up your creator profile first.", status=403)
    token = request.api_token
    token.mode = selected
    token.save(update_fields=["mode"])
    return success(account_data(token))


@endpoint("GET", auth="required")
def sessions(request):
    user = request.user
    keys, active_browser_sessions = browser_sessions(user)
    live_api_sessions = user.api_tokens.filter(
        expires_at__gt=timezone.now(), auth_hash=user.get_session_auth_hash()
    ).order_by("-created_at", "-pk")
    browser = keys.filter(session_key__in=active_browser_sessions.filter(
        expire_date__gt=timezone.now()
    ).values("session_key")).order_by("-created_at", "-pk")
    sessions_by_type = {
        "api": paginate(request, live_api_sessions, lambda token: {
            "id": token.pk,
            "created_at": token.created_at,
            "expires_at": token.expires_at,
            "current": token.pk == request.api_token.pk,
        }),
        "browser": paginate(request, browser, lambda session: {
            "id": session.pk,
            "created_at": session.created_at,
        }),
    }
    return success(sessions_by_type)


@endpoint("DELETE", auth="required", rate=("api-sessions", 15, 60))
def revoke_session(request, kind, session_id):
    if kind == "api":
        token = get_object_or_404(request.user.api_tokens, pk=session_id)
        token.delete()
    elif kind == "browser":
        key = get_object_or_404(AccountSession, user=request.user, pk=session_id)
        with transaction.atomic():
            Session.objects.filter(session_key=key.session_key).delete()
            key.delete()
    else:
        return error("not_found", "The requested resource was not found.", status=404)
    return success({"revoked": True})


@endpoint("GET")
def profile(request, username):
    user = get_object_or_404(User.objects.select_related("profile"), username=username, is_active=True)
    return success(public_profile(user))
