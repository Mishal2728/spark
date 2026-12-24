from django.contrib import admin

from .models import Contribution, Feedback, Reply


@admin.action(description="Hide selected entries")
def hide_entries(_admin, _request, queryset):
    queryset.update(is_visible=False)


@admin.action(description="Restore selected entries")
def restore_entries(_admin, _request, queryset):
    queryset.update(is_visible=True)


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("product", "author", "tried", "usefulness", "is_visible", "created_at")
    list_filter = ("is_visible", "tried", "created_at")
    search_fields = ("author__username", "product__name", "body")
    actions = (hide_entries, restore_entries)
    readonly_fields = ("author", "product", "created_at", "updated_at")


@admin.register(Contribution)
class ContributionAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "product", "author", "status", "is_visible", "created_at")
    list_filter = ("is_visible", "kind", "status", "created_at")
    search_fields = ("title", "body", "author__username", "product__name")
    actions = (hide_entries, restore_entries)
    readonly_fields = ("author", "product", "created_at", "updated_at")


@admin.register(Reply)
class ReplyAdmin(admin.ModelAdmin):
    list_display = ("__str__", "contribution", "feedback", "is_visible", "created_at")
    list_filter = ("is_visible", "created_at")
    search_fields = ("body", "author__username", "contribution__title", "feedback__product__name")
    actions = (hide_entries, restore_entries)
    readonly_fields = ("author", "contribution", "feedback", "parent", "created_at")
