from django.contrib import admin, messages
from django.contrib.auth import get_permission_codename, get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.sessions.models import Session
from django.db import transaction
from django.utils.html import format_html

from .models import AccountSession, Profile, Report

User = get_user_model()
admin.site.unregister(User)


@admin.register(User)
class SparkUserAdmin(UserAdmin):
    list_filter = (*UserAdmin.list_filter, "profile__is_creator")
    actions = ("suspend_accounts", "restore_accounts")

    def can_manage(self, request, account):
        if account.pk == request.user.pk:
            return False
        if account.is_superuser:
            return False
        return request.user.is_superuser or not account.is_staff

    def has_change_permission(self, request, obj=None):
        permission = super().has_change_permission(request, obj)
        if obj is not None and obj != request.user and (obj.is_superuser or obj.is_staff):
            return permission and request.user.is_superuser and not obj.is_superuser
        return permission

    def has_delete_permission(self, request, obj=None):
        permission = super().has_delete_permission(request, obj)
        return permission and (obj is None or self.can_manage(request, obj))

    def get_readonly_fields(self, request, obj=None):
        fields = tuple(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser:
            fields += ("is_staff", "is_superuser", "groups", "user_permissions", "is_active")
        if obj == request.user:
            fields += ("is_active", "is_staff", "is_superuser")
        return tuple(dict.fromkeys(fields))

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions

    @admin.action(description="Suspend selected non-staff accounts", permissions=["change"])
    def suspend_accounts(self, request, queryset):
        accounts = [account.pk for account in queryset if account.is_active and self.can_manage(request, account)]
        with transaction.atomic():
            changed = User.objects.filter(pk__in=accounts).update(is_active=False)
            records = AccountSession.objects.filter(user_id__in=accounts)
            Session.objects.filter(session_key__in=records.values("session_key")).delete()
            records.delete()
        self.message_user(request, f"Suspended {changed} accounts.", messages.SUCCESS)

    @admin.action(description="Restore selected suspended accounts", permissions=["change"])
    def restore_accounts(self, request, queryset):
        accounts = [account.pk for account in queryset if not account.is_active and self.can_manage(request, account)]
        changed = User.objects.filter(pk__in=accounts).update(is_active=True)
        self.message_user(request, f"Restored {changed} accounts.", messages.SUCCESS)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "is_creator")
    list_filter = ("is_creator",)
    search_fields = ("user__username", "display_name")
    readonly_fields = ("user",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("kind", "reason", "reporter", "status", "created_at")
    list_filter = ("status", "kind", "reason")
    search_fields = ("detail", "reporter__username")
    list_select_related = ("reporter", "content_type")
    readonly_fields = ("kind", "reason", "reporter", "detail", "reported_item", "created_at")
    fields = (*readonly_fields, "status")
    actions = ("resolve_reports", "dismiss_reports", "hide_reported_content")

    def has_add_permission(self, request):
        return False

    @admin.display(description="Reported item")
    def reported_item(self, report):
        target = report.content_object
        if not target:
            return "The item has been removed."
        if report.kind == Report.Kind.MESSAGE:
            return f"Reported message #{target.pk}. The report details are visible above."
        return format_html("{} (record #{})", target, target.pk)

    @admin.action(description="Mark selected reports resolved", permissions=["change"])
    def resolve_reports(self, request, queryset):
        self._set_status(request, queryset, Report.Status.RESOLVED)

    @admin.action(description="Dismiss selected reports", permissions=["change"])
    def dismiss_reports(self, request, queryset):
        self._set_status(request, queryset, Report.Status.DISMISSED)

    def _set_status(self, request, queryset, status):
        changed = queryset.update(status=status)
        self.message_user(request, f"Updated {changed} reports.", messages.SUCCESS)

    @admin.action(description="Hide reported content and resolve reports", permissions=["change"])
    def hide_reported_content(self, request, queryset):
        changed = 0
        hide_flags = {
            Report.Kind.PRODUCT: ("is_hidden", True),
            Report.Kind.PROBLEM: ("is_hidden", True),
            Report.Kind.PROBLEM_COMMENT: ("is_hidden", True),
            Report.Kind.PROPOSAL: ("is_hidden", True),
            Report.Kind.MESSAGE: ("is_hidden", True),
            Report.Kind.REVIEW: ("is_visible", False),
            Report.Kind.SUGGESTION: ("is_visible", False),
            Report.Kind.DISCUSSION: ("is_visible", False),
            Report.Kind.FEEDBACK: ("is_visible", False),
            Report.Kind.COMMENT: ("is_visible", False),
        }
        for report in queryset.filter(status=Report.Status.OPEN).select_related("content_type"):
            target = report.content_object
            if target and report.kind in hide_flags:
                opts = target._meta
                permission = f"{opts.app_label}.{get_permission_codename('change', opts)}"
                if not request.user.has_perm(permission):
                    continue
                field, value = hide_flags[report.kind]
                with transaction.atomic():
                    type(target)._default_manager.filter(pk=target.pk).update(**{field: value})
                    Report.objects.filter(pk=report.pk).update(status=Report.Status.RESOLVED)
                changed += 1
        self.message_user(request, f"Hid content and resolved {changed} reports.", messages.SUCCESS)
