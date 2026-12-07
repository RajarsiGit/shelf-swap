from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "first_name", "neighbourhood", "city", "is_staff", "date_joined")
    list_filter = BaseUserAdmin.list_filter + ("city",)
    search_fields = ("username", "email", "first_name", "last_name", "neighbourhood")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Shelf Swap profile", {"fields": ("bio", "neighbourhood", "city", "avatar")}),
    )
