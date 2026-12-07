from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Exists, OuterRef, Q
from django.urls import reverse


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class ItemQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def with_availability(self):
        """Annotate `is_on_loan` in one query instead of N+1 lookups."""
        from loans.models import ACTIVE_STATUSES, Loan

        active_loans = Loan.objects.filter(item=OuterRef("pk"), status__in=ACTIVE_STATUSES)
        return self.annotate(is_on_loan=Exists(active_loans))

    def search(self, query: str):
        query = (query or "").strip()
        if not query:
            return self
        return self.filter(Q(title__icontains=query) | Q(description__icontains=query))

    def near(self, neighbourhood: str = "", city: str = ""):
        qs = self
        if city:
            qs = qs.filter(owner__city__iexact=city.strip())
        if neighbourhood:
            qs = qs.filter(owner__neighbourhood__icontains=neighbourhood.strip())
        return qs


class Item(models.Model):
    class Condition(models.TextChoices):
        NEW = "new", "New"
        GOOD = "good", "Good"
        FAIR = "fair", "Fair"
        WORN = "worn", "Well used"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="items")
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="items")
    condition = models.CharField(max_length=10, choices=Condition.choices, default=Condition.GOOD)
    image = models.ImageField(upload_to="items/%Y/%m/", blank=True)
    max_loan_days = models.PositiveSmallIntegerField(
        default=14,
        validators=[MinValueValidator(1), MaxValueValidator(settings.SHELF_SWAP["MAX_LOAN_DAYS"])],
        help_text="The longest you're happy to lend this for.",
    )
    is_active = models.BooleanField(
        default=True, help_text="Untick to hide this item from browsing without deleting its history."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ItemQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["is_active", "-created_at"])]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("items:detail", args=[self.pk])

    @property
    def active_loan(self):
        from loans.models import ACTIVE_STATUSES

        return self.loans.filter(status__in=ACTIVE_STATUSES).select_related("borrower").first()

    @property
    def is_available(self) -> bool:
        # Prefer the annotation from with_availability() when present.
        on_loan = getattr(self, "is_on_loan", None)
        if on_loan is None:
            on_loan = self.active_loan is not None
        return self.is_active and not on_loan
