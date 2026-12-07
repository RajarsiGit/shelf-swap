"""
Loan lifecycle (a small state machine):

    requested ──approve──▶ approved ──hand_over──▶ borrowed ──mark_returned──▶ returned
        │                     │
        ├──decline──▶ declined │
        └──cancel───▶ cancelled ◀──cancel──┘

* Owners approve / decline / hand over / mark returned.
* Borrowers cancel (before handover).
* At most one loan per item can be approved or borrowed at a time. This is
  enforced in code AND by a partial unique index, so concurrent approvals
  can't both win.
"""

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone


class LoanStatus(models.TextChoices):
    REQUESTED = "requested", "Requested"
    APPROVED = "approved", "Approved"
    DECLINED = "declined", "Declined"
    CANCELLED = "cancelled", "Cancelled"
    BORROWED = "borrowed", "Borrowed"
    RETURNED = "returned", "Returned"


# Statuses where the item is promised to / with a borrower.
ACTIVE_STATUSES = [LoanStatus.APPROVED, LoanStatus.BORROWED]
# Statuses where the loan still needs attention from someone.
OPEN_STATUSES = [LoanStatus.REQUESTED, *ACTIVE_STATUSES]


class InvalidTransition(ValidationError):
    pass


# action -> (allowed from-statuses, to-status, who may do it)
TRANSITIONS = {
    "approve": ({LoanStatus.REQUESTED}, LoanStatus.APPROVED, "owner"),
    "decline": ({LoanStatus.REQUESTED}, LoanStatus.DECLINED, "owner"),
    "cancel": ({LoanStatus.REQUESTED, LoanStatus.APPROVED}, LoanStatus.CANCELLED, "borrower"),
    "hand_over": ({LoanStatus.APPROVED}, LoanStatus.BORROWED, "owner"),
    "mark_returned": ({LoanStatus.BORROWED}, LoanStatus.RETURNED, "owner"),
}

ACTION_LABELS = {
    "approve": "Approve request",
    "decline": "Decline",
    "cancel": "Cancel request",
    "hand_over": "Mark as handed over",
    "mark_returned": "Mark as returned",
}


class LoanQuerySet(models.QuerySet):
    def involving(self, user):
        return self.filter(Q(borrower=user) | Q(item__owner=user))

    def open(self):
        return self.filter(status__in=OPEN_STATUSES)

    def overdue(self, today=None):
        today = today or timezone.localdate()
        return self.filter(status=LoanStatus.BORROWED, due_date__lt=today)


class Loan(models.Model):
    Status = LoanStatus

    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="loans")
    borrower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="borrowings")
    status = models.CharField(max_length=12, choices=LoanStatus.choices, default=LoanStatus.REQUESTED, db_index=True)
    note = models.TextField("message to owner", blank=True, max_length=1000)
    start_date = models.DateField()
    due_date = models.DateField()

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    handed_over_at = models.DateTimeField(null=True, blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    last_reminder_on = models.DateField(null=True, blank=True)

    objects = LoanQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["item"],
                condition=Q(status__in=ACTIVE_STATUSES),
                name="loan_one_active_per_item",
                violation_error_message="This item is already promised to someone else.",
            ),
            models.UniqueConstraint(
                fields=["item", "borrower"],
                condition=Q(status=LoanStatus.REQUESTED),
                name="loan_one_pending_request_per_borrower",
                violation_error_message="You already have a pending request for this item.",
            ),
            models.CheckConstraint(condition=Q(due_date__gte=F("start_date")), name="loan_due_after_start"),
        ]
        indexes = [models.Index(fields=["status", "due_date"])]

    def __str__(self) -> str:
        return f"{self.item} → {self.borrower} ({self.get_status_display()})"

    def get_absolute_url(self) -> str:
        return reverse("loans:detail", args=[self.pk])

    # --- convenience -----------------------------------------------------------

    @property
    def owner(self):
        return self.item.owner

    def is_party(self, user) -> bool:
        return user.is_authenticated and user.pk in (self.borrower_id, self.item.owner_id)

    def other_party(self, user):
        return self.owner if user.pk == self.borrower_id else self.borrower

    @property
    def is_overdue(self) -> bool:
        return self.status == LoanStatus.BORROWED and self.due_date < timezone.localdate()

    @property
    def days_left(self) -> int:
        return (self.due_date - timezone.localdate()).days

    @property
    def days_overdue(self) -> int:
        return max(0, -self.days_left) if self.is_overdue else 0

    @property
    def returned_on_time(self):
        if self.status != LoanStatus.RETURNED or not self.returned_at:
            return None
        return timezone.localdate(self.returned_at) <= self.due_date

    # --- state machine ---------------------------------------------------------

    def _role(self, user) -> str | None:
        if user.pk == self.item.owner_id:
            return "owner"
        if user.pk == self.borrower_id:
            return "borrower"
        return None

    def allowed_actions(self, user) -> list[tuple[str, str]]:
        role = self._role(user)
        return [
            (action, ACTION_LABELS[action])
            for action, (sources, _target, actor) in TRANSITIONS.items()
            if actor == role and self.status in sources
        ]

    def transition(self, action: str, user) -> list["Loan"]:
        """Apply `action` as `user`. Returns other loans affected (auto-declined)."""
        if action not in TRANSITIONS:
            raise InvalidTransition(f"Unknown action “{action}”.")
        sources, target, actor = TRANSITIONS[action]
        if self._role(user) != actor:
            raise PermissionDenied(f"Only the {actor} can do that.")

        with transaction.atomic():
            # Lock this loan row so double-clicks / concurrent requests serialise.
            locked = Loan.objects.select_for_update().select_related("item").get(pk=self.pk)
            if locked.status not in sources:
                raise InvalidTransition(
                    f"Can't {action.replace('_', ' ')} a loan that is {locked.get_status_display().lower()}."
                )

            now = timezone.now()
            side_effects: list[Loan] = []

            if action == "approve":
                if not locked.item.is_active:
                    raise InvalidTransition("This item is hidden; un-hide it before approving requests.")
                if Loan.objects.filter(item=locked.item, status__in=ACTIVE_STATUSES).exists():
                    raise InvalidTransition("This item is already promised to someone else.")
                locked.decided_at = now
                # Everyone else waiting on this item gets a polite automatic decline.
                side_effects = list(
                    Loan.objects.select_for_update()
                    .filter(item=locked.item, status=LoanStatus.REQUESTED)
                    .exclude(pk=locked.pk)
                )
                for other in side_effects:
                    other.status = LoanStatus.DECLINED
                    other.decided_at = now
                    other.save(update_fields=["status", "decided_at", "updated_at"])
            elif action == "decline":
                locked.decided_at = now
            elif action == "hand_over":
                locked.handed_over_at = now
            elif action == "mark_returned":
                locked.returned_at = now

            locked.status = target
            locked.save()

        # Refresh the caller's instance so templates see the new state.
        self.refresh_from_db()
        return side_effects


class Message(models.Model):
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    body = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.sender}: {self.body[:40]}"


class Review(models.Model):
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_given")
    reviewee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_received")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True, max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["loan", "reviewer"], name="review_once_per_loan"),
            models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name="review_rating_1_to_5"),
            models.CheckConstraint(condition=~Q(reviewer=F("reviewee")), name="review_not_self"),
        ]

    def __str__(self) -> str:
        return f"{self.reviewer} → {self.reviewee}: {self.rating}★"
