from django.contrib.auth.models import AbstractUser
from django.db import models
from django.urls import reverse


class User(AbstractUser):
    """Custom user so we can add profile fields without a separate table."""

    email = models.EmailField("email address", unique=True)
    bio = models.TextField(blank=True, max_length=500)
    neighbourhood = models.CharField(
        max_length=100, blank=True, help_text="Your area, e.g. Gachibowli or Indiranagar."
    )
    city = models.CharField(max_length=100, blank=True)
    avatar = models.ImageField(upload_to="avatars/", blank=True)

    class Meta:
        indexes = [models.Index(fields=["city", "neighbourhood"])]

    def __str__(self) -> str:
        return self.display_name

    def get_absolute_url(self) -> str:
        return reverse("accounts:profile", args=[self.username])

    @property
    def display_name(self) -> str:
        return self.get_full_name() or self.username

    @property
    def location(self) -> str:
        return ", ".join(part for part in (self.neighbourhood, self.city) if part)

    def trust_summary(self):
        """Reputation built from reviews received and on-time returns."""
        from loans.trust import trust_summary  # local import avoids an app cycle

        return trust_summary(self)
