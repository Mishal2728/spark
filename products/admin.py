from django.contrib import admin
from django.utils import timezone

from .models import Category, Product, ProductUpdate


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ["name"]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "creator", "state", "is_hidden", "status", "category", "updated_at"]
    search_fields = ["name", "summary", "creator__username"]
    list_filter = ["state", "is_hidden", "status", "category"]
    readonly_fields = ["slug", "created_at", "updated_at", "published_at", "launched_at"]
    list_select_related = ["creator", "category"]
    actions = ["archive_products"]

    @admin.action(description="Archive selected products")
    def archive_products(self, request, queryset):
        count = queryset.update(state=Product.State.ARCHIVED, updated_at=timezone.now())
        self.message_user(request, f"Archived {count} product listings.")


@admin.register(ProductUpdate)
class ProductUpdateAdmin(admin.ModelAdmin):
    list_display = ["title", "product", "created_at"]
    search_fields = ["product__name", "title", "body"]
    list_select_related = ["product"]
