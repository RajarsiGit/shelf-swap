from django.contrib import admin

from .models import Loan, Message, Review


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ("sender", "body", "created_at")
    can_delete = False


class ReviewInline(admin.TabularInline):
    model = Review
    extra = 0
    readonly_fields = ("reviewer", "reviewee", "rating", "comment", "created_at")
    can_delete = False


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ("item", "borrower", "status", "start_date", "due_date", "is_overdue", "created_at")
    list_filter = ("status", "due_date")
    search_fields = ("item__title", "borrower__username", "item__owner__username")
    list_select_related = ("item", "borrower")
    autocomplete_fields = ("item", "borrower")
    readonly_fields = ("created_at", "updated_at", "decided_at", "handed_over_at", "returned_at", "last_reminder_on")
    inlines = [MessageInline, ReviewInline]
    date_hierarchy = "created_at"

    @admin.display(boolean=True, description="Overdue")
    def is_overdue(self, obj):
        return obj.is_overdue


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("loan", "reviewer", "reviewee", "rating", "created_at")
    list_filter = ("rating",)
    search_fields = ("reviewer__username", "reviewee__username", "comment")
