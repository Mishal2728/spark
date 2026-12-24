from urllib.parse import urlencode

from django.contrib import admin, messages
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.conf import settings as django_settings
from .firebase import FirebaseError
from .forms import EmailSignInForm, PasswordChangeForm
from django.contrib.auth.views import LoginView
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from community.models import Conversation, Problem, ProblemReaction
from products.models import Category, Product, ProductActivity, ProductVisitor
from validation.models import Contribution, Feedback

from .forms import (
    AppearanceForm, ConfirmDeleteForm, CreatorOnboardingForm, ProfileForm, PublicOnboardingForm,
    RegistrationForm, ReportForm, UsernameForm,
)
from .models import AccountSession, Block, CreatorFollow, Profile, Report
from .security import rate_limit
from .services import record_report, report_target, set_account_blocked, set_creator_following
from .signals import remember_session

User = get_user_model()


def internal_next(request, default=""):
    target = request.POST.get("next") or request.GET.get("next", "")
    if target.startswith("/") and not target.startswith("//") and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return default


@require_safe
def home(request):
    products = public_products().order_by("-published_at", "-pk")
    featured = (
        products.filter(Q(seeking_feedback=True) | Q(seeking_testers=True))
        .exclude(feedback_request="")
        .first()
    )
    recent = products.exclude(pk=featured.pk) if featured else products
    categories = Category.objects.filter(
        slug__in=("everyday-life", "education", "productivity", "creative-projects", "physical-products")
    )
    publish_url = reverse("products:create")
    if not (request.user.is_authenticated and request.user.profile.is_creator):
        publish_url = f"{reverse('creator_setup')}?{urlencode({'next': publish_url})}"
    return render(request, "accounts/home.html", {
        "indexable": True,
        "publish_url": publish_url,
        "featured": featured,
        "recent": recent[:5],
        "categories": categories,
        "recent_problems": Problem.objects.public().order_by("-created_at", "-pk")[:3],
    })


@method_decorator(rate_limit("sign-in", maximum=12, seconds=60), name="dispatch")
class SignIn(LoginView):
    template_name = "accounts/auth.html"
    redirect_authenticated_user = True
    extra_context = {"title": "Sign in"}

    def get_form_class(self):
        if django_settings.FIREBASE_CONFIG and self.request.GET.get("legacy") != "1":
            return EmailSignInForm
        return super().get_form_class()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["firebase_login"] = bool(django_settings.FIREBASE_CONFIG)
        return context


@require_http_methods(["GET", "POST"])
@rate_limit("registration", maximum=6, seconds=60)
def register(request):
    if request.user.is_authenticated:
        return redirect(internal_next(request, reverse("dashboard")))
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    next_url = internal_next(request)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
        except FirebaseError as exc:
            form.add_error(None, str(exc))
        except IntegrityError:
            form.add_error("username", "This username is already in use.")
        else:
            login(request, user)
            request.session["mode"] = "public"
            request.session["welcome_next"] = next_url
            return redirect("welcome")
    return render(request, "accounts/auth.html", {
        "form": form, "title": "Join Spark", "subtext": "Create an account to save products, post problems or give feedback.",
        "registering": True, "next": next_url,
    })


@login_required
@require_POST
def sign_out(request):
    logout(request)
    return redirect("home")


@login_required
@require_http_methods(["GET", "POST"])
def welcome(request):
    profile = request.user.profile
    form = PublicOnboardingForm(request.POST if request.method == "POST" else None, instance=profile)
    if request.method == "POST" and (request.POST.get("skip") == "1" or form.is_valid()):
        if request.POST.get("skip") != "1":
            form.save()
        profile.public_onboarded = True
        profile.save(update_fields=["public_onboarded"])
        return redirect(request.session.pop("welcome_next", "") or "products:discover")
    return render(request, "accounts/form.html", {
        "form": form, "title": "What interests you?", "subtext": "Pick categories for product suggestions.",
        "action": "Continue", "skip": True,
    })


@login_required
@require_http_methods(["GET", "POST"])
def creator_setup(request):
    profile = request.user.profile
    next_url = internal_next(request, reverse("creator_dashboard"))
    if profile.is_creator:
        return redirect(next_url)
    form = CreatorOnboardingForm(request.POST if request.method == "POST" else None, instance=profile)
    if request.method == "POST" and form.is_valid():
        creator = form.save(commit=False)
        creator.is_creator = True
        creator.save(update_fields=["is_creator", "display_name", "bio"])
        request.session["mode"] = "creator"
        messages.success(request, "Creator profile created.")
        return redirect(next_url)
    return render(request, "accounts/form.html", {
        "form": form, "title": "Create your public profile", "subtext": "People will see this profile on your products.",
        "action": "Create profile", "creator_steps": True, "next": next_url,
    })


@login_required
@require_POST
def switch_mode(request, mode):
    if mode not in ("public", "creator"):
        raise Http404
    if mode == "creator" and not request.user.profile.is_creator:
        return redirect("creator_setup")
    request.session["mode"] = mode
    return redirect("creator_dashboard" if mode == "creator" else "dashboard")


def public_products():
    return Product.objects.public().select_related("creator", "creator__profile", "category").prefetch_related("media")


@login_required
@require_safe
def dashboard(request):
    user = request.user
    if request.session.get("mode") == "creator" and user.profile.is_creator:
        return redirect("creator_dashboard")
    recommended = public_products().exclude(creator=user)
    if user.profile.interests.exists():
        recommended = recommended.filter(category__interested_profiles=user.profile)
    return render(request, "accounts/dashboard.html", {
        "recommended": recommended.order_by("-published_at")[:5],
        "reviews": Contribution.objects.public().filter(author=user, kind="review").select_related("product")[:8],
        "suggestions": Contribution.objects.public().filter(author=user, kind__in=Contribution.SUGGESTION_KINDS).select_related("product")[:8],
        "feedback_items": Feedback.objects.public().filter(author=user).select_related("product")[:8],
        "problems": Problem.objects.public().filter(owner=user)[:8],
        "supported": Problem.objects.public().filter(reactions__user=user, reactions__kind=ProblemReaction.Kind.SUPPORT)[:8],
        "interests": public_products().filter(activities__user=user, activities__kind=ProductActivity.Kind.INTEREST)[:8],
    })


@login_required
@require_safe
def creator_dashboard(request):
    if not request.user.profile.is_creator:
        return redirect("creator_setup")
    user = request.user
    products = Product.objects.filter(creator=user).select_related("category").order_by("-updated_at")
    published = list(products.filter(state=Product.State.PUBLISHED)[:8])
    product_ids = [product.pk for product in published]
    views = dict(ProductVisitor.objects.filter(product_id__in=product_ids).values("product_id")
                 .annotate(total=Sum("views")).values_list("product_id", "total"))
    interest = dict(ProductActivity.objects.filter(
        product_id__in=product_ids, kind=ProductActivity.Kind.INTEREST, user__is_active=True,
    ).values("product_id").annotate(total=Count("pk")).values_list("product_id", "total"))
    for product in published:
        product.view_total = views.get(product.pk, 0)
        product.interest_total = interest.get(product.pk, 0)
    inquiries = Conversation.objects.for_user(user).exclude(kind=Conversation.Kind.GENERAL).order_by("-last_message_at")
    return render(request, "accounts/creator.html", {
        "published": published,
        "drafts": products.filter(state=Product.State.DRAFT)[:8],
        "feedback_items": Feedback.objects.public().filter(product__creator=user).select_related("product", "author")[:8],
        "contributions": Contribution.objects.public().filter(product__creator=user).select_related("product", "author")[:8],
        "inquiries": inquiries[:8],
    })


@login_required
@require_safe
def library(request):
    tab = request.GET.get("tab", "saved")
    if tab not in ("saved", "following", "creators"):
        tab = "saved"
    if tab == "creators":
        items = CreatorFollow.objects.filter(follower=request.user, creator__is_active=True).select_related(
            "creator", "creator__profile"
        ).order_by("-created_at")
    else:
        kind = ProductActivity.Kind.SAVE if tab == "saved" else ProductActivity.Kind.FOLLOW
        items = public_products().filter(activities__user=request.user, activities__kind=kind).order_by("-activities__created_at")
    page = Paginator(items, 15).get_page(request.GET.get("page"))
    return render(request, "accounts/library.html", {"tab": tab, "page": page})


@require_safe
def profile(request, username):
    member = get_object_or_404(User.objects.select_related("profile"), username=username, is_active=True)
    viewer = request.user if request.user.is_authenticated else None
    follows = blocked_by_viewer = interactions_blocked = False
    if viewer and viewer != member:
        follows = CreatorFollow.objects.filter(follower=viewer, creator=member).exists()
        blocked_by_viewer = Block.objects.filter(blocker=viewer, blocked=member).exists()
        interactions_blocked = blocked_by_viewer or Block.objects.filter(blocker=member, blocked=viewer).exists()
    return render(request, "accounts/profile.html", {
        "indexable": True, "page_description": member.profile.bio,
        "member": member, "follows": follows, "blocked_by_viewer": blocked_by_viewer,
        "interactions_blocked": interactions_blocked,
        "products": public_products().filter(creator=member).order_by("-published_at")[:12],
        "problems": Problem.objects.public().filter(owner=member)[:12],
    })


@login_required
@require_POST
@rate_limit("follow-creator", maximum=30)
def follow_creator(request, username):
    member = get_object_or_404(User, username=username, is_active=True, profile__is_creator=True)
    set_creator_following(request.user, member, request.POST.get("intent") != "remove")
    return redirect("profile", username=username)


@login_required
@require_POST
@rate_limit("block-user", maximum=20)
def block(request, username):
    member = get_object_or_404(User, username=username)
    blocked = request.POST.get("intent") != "remove"
    set_account_blocked(request.user, member, blocked)
    if not blocked:
        messages.success(request, "User unblocked.")
        return redirect("blocked")
    messages.success(request, "User blocked.")
    return redirect("profile", username=username)


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("settings", maximum=20)
def settings(request):
    account = User.objects.get(pk=request.user.pk)
    username_form = UsernameForm(request.POST if request.method == "POST" else None, instance=account)
    form = ProfileForm(request.POST if request.method == "POST" else None, instance=request.user.profile)
    if request.method == "POST" and username_form.is_valid() and form.is_valid():
        try:
            with transaction.atomic():
                username_form.save()
                form.save()
        except IntegrityError:
            username_form.add_error("username", "This username is already in use.")
        else:
            messages.success(request, "Profile saved.")
            return redirect("settings")
    return render(request, "accounts/settings.html", {"form": form, "username_form": username_form})


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("password", maximum=8)
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            update_session_auth_hash(request, user)
            others = AccountSession.objects.filter(user=user).exclude(session_key=request.session.session_key)
            Session.objects.filter(session_key__in=others.values("session_key")).delete()
            others.delete()
            remember_session(request, user)
        messages.success(request, "Password changed. Your other sessions were signed out.")
        return redirect("sessions")
    return setting_form(request, form, "Change password", "Change password")


@require_POST
def set_theme(request):
    theme = request.POST.get("appearance")
    if theme not in (Profile.Appearance.LIGHT, Profile.Appearance.DARK):
        return HttpResponseBadRequest("Choose light or dark.")
    if request.user.is_authenticated:
        profile = request.user.profile
        profile.appearance = theme
        profile.save(update_fields=["appearance"])
    response = (HttpResponse(status=204) if request.headers.get("X-Requested-With") == "fetch"
                else redirect(internal_next(request, reverse("home"))))
    if not request.user.is_authenticated:
        response.set_cookie("spark_theme", theme, max_age=31536000, httponly=True,
                            secure=request.is_secure(), samesite="Lax")
    return response


@login_required
@require_http_methods(["GET", "POST"])
def appearance(request):
    form = AppearanceForm(request.POST if request.method == "POST" else None, instance=request.user.profile)
    form.fields["appearance"].choices = [("light", "White"), ("dark", "Black")]
    if form.initial.get("appearance") == "system":
        form.initial["appearance"] = "light"
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Appearance saved.")
        return redirect("appearance")
    return setting_form(request, form, "Appearance", "Save appearance")


@login_required
@require_http_methods(["GET", "POST"])
def sessions(request):
    user_sessions = AccountSession.objects.filter(user=request.user)
    current = request.session.session_key
    if request.method == "POST":
        other = user_sessions.exclude(session_key=current)
        if request.POST.get("all") != "1":
            other = other.filter(pk=request.POST.get("session_id", "") if request.POST.get("session_id", "").isdigit() else 0)
        with transaction.atomic():
            Session.objects.filter(session_key__in=other.values("session_key")).delete()
            other.delete()
        messages.success(request, "Selected sessions signed out.")
        return redirect("sessions")
    valid = Session.objects.filter(expire_date__gt=timezone.now()).values("session_key")
    return render(request, "accounts/sessions.html", {
        "sessions": user_sessions.filter(session_key__in=valid).order_by("-created_at"), "current": current,
    })


@login_required
@require_safe
def blocked(request):
    return render(request, "accounts/blocked.html", {"blocks": request.user.blocks.select_related("blocked")})


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("account-deletion", maximum=5)
def delete_account(request):
    form = ConfirmDeleteForm(request.user, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = request.user
        with transaction.atomic():
            form.delete_remote()
            Session.objects.filter(session_key__in=user.account_sessions.values("session_key")).delete()
            logout(request)
            user.delete()
        messages.success(request, "Account deleted.")
        return redirect("home")
    return setting_form(request, form, "Delete account", "Delete account",
                        "This permanently deletes your profile, products and contributions.", destructive=True)


def setting_form(request, form, title, action, subtext="", destructive=False):
    return render(request, "accounts/settings.html", {
        "form": form, "title": title, "action": action, "subtext": subtext, "destructive": destructive,
    })


@login_required
@require_http_methods(["GET", "POST"])
@rate_limit("report", maximum=10, seconds=60)
def report(request, kind, pk):
    target = report_target(kind, pk, request.user)
    form = ReportForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        _, created = record_report(request.user, kind, target, form.cleaned_data)
        messages.success(request, "Report sent to the moderators." if created else "You already have an open report for this item.")
        return redirect(internal_next(request, reverse("dashboard")))
    return render(request, "accounts/form.html", {
        "form": form, "title": f"Report {Report.Kind(kind).label.lower()}",
        "subtext": "Your report is shared with moderators.", "action": "Send report", "next": internal_next(request),
    })


@require_safe
def moderation(request):
    if not request.user.has_perm("accounts.view_report") and not request.user.has_perm("accounts.change_report"):
        raise PermissionDenied
    status = request.GET.get("status", Report.Status.OPEN)
    if status not in Report.Status.values:
        status = Report.Status.OPEN
    reports = Report.objects.filter(status=status).select_related("reporter", "content_type")
    return render(request, "admin/moderation.html", {
        **admin.site.each_context(request),
        "title": "Report queue",
        "page": Paginator(reports, 25).get_page(request.GET.get("page")),
        "statuses": Report.Status.choices,
        "status": status,
        "stats": {
            "Public products": Product.objects.public().count(),
            "Active accounts": User.objects.filter(is_active=True).count(),
            "Active creators": Profile.objects.filter(is_creator=True, user__is_active=True).count(),
            "Open reports": Report.objects.filter(status=Report.Status.OPEN).count(),
        },
    })
