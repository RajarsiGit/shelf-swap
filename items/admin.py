from django.contrib import admin

from .models import Category, Item


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "category", "condition", "max_loan_days", "is_active", "created_at")
    list_filter = ("is_active", "category", "condition")
    search_fields = ("title", "description", "owner__username", "owner__email")
    list_select_related = ("owner", "category")
    autocomplete_fields = ("owner",)
    date_hierarchy = "created_at"
