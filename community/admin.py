from django.contrib import admin

from .models import Problem, ProblemComment, Proposal


@admin.register(Problem)
class ProblemAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "created_at", "is_hidden", "archived_at")
    list_filter = ("is_hidden", "created_at")
    search_fields = ("title", "description", "owner__username")
    list_select_related = ("owner",)
    actions = ["hide_selected"]

    @admin.action(description="Hide selected problems")
    def hide_selected(self, request, queryset):
        queryset.update(is_hidden=True)


@admin.register(ProblemComment)
class ProblemCommentAdmin(admin.ModelAdmin):
    list_display = ("problem", "author", "created_at", "is_hidden")
    list_filter = ("is_hidden", "created_at")
    search_fields = ("problem__title", "author__username", "body")
    list_select_related = ("problem", "author")
    actions = ["hide_selected"]

    @admin.action(description="Hide selected comments")
    def hide_selected(self, request, queryset):
        queryset.update(is_hidden=True)


@admin.register(Proposal)
class ProposalAdmin(admin.ModelAdmin):
    list_display = ("title", "problem", "creator", "kind", "created_at", "is_hidden")
    list_filter = ("kind", "is_hidden", "created_at")
    search_fields = ("title", "body", "creator__username")
    list_select_related = ("problem", "creator")
