"""Create demo members, items and a few loans so the UI has something to show.

    python manage.py seed_demo            # add demo data
    python manage.py seed_demo --reset    # wipe demo users first

All demo accounts use the password printed at the end. Never run this in production.
"""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import User
from items.models import Category, Item
from loans.models import Loan, LoanStatus, Review

DEMO_PASSWORD = "swap-demo-2026"

MEMBERS = [
    ("asha", "Asha", "Rao", "Gachibowli", "Hyderabad"),
    ("vikram", "Vikram", "Iyer", "Kondapur", "Hyderabad"),
    ("meera", "Meera", "Shah", "Madhapur", "Hyderabad"),
    ("dev", "Dev", "Menon", "Gachibowli", "Hyderabad"),
]

ITEMS = [
    ("asha", "books", "Sapiens — Yuval Noah Harari", "Paperback, a few pencil notes in the margins.", "good", 21),
    ("asha", "board-games", "Catan (base game)", "All pieces present. Great for 3–4 players.", "good", 7),
    ("vikram", "tools", "Bosch cordless drill", "Comes with two batteries and a bit set.", "good", 5),
    ("vikram", "outdoor", "4-person camping tent", "Waterproof, pitched in 10 minutes.", "fair", 10),
    ("meera", "electronics", "Projector (1080p)", "HDMI + USB-C. Perfect for a movie night.", "new", 3),
    ("meera", "kitchen", "Stand mixer", "5L bowl, dough hook and whisk included.", "good", 7),
    ("dev", "books", "Designing Data-Intensive Applications", "Hardcover, like new.", "new", 30),
    ("dev", "sports", "Badminton racquet set", "Two racquets and a tube of shuttles.", "worn", 14),
]


class Command(BaseCommand):
    help = "Seed demo users, items and loans (development only)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo users first.")

    def handle(self, *args, reset=False, **options):
        if not settings.DEBUG:
            raise CommandError("Refusing to seed demo data with DEBUG=False.")

        usernames = [m[0] for m in MEMBERS]
        if reset:
            Loan.objects.filter(borrower__username__in=usernames).delete()
            Loan.objects.filter(item__owner__username__in=usernames).delete()
            User.objects.filter(username__in=usernames).delete()

        users = {}
        for username, first, last, hood, city in MEMBERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults=dict(
                    email=f"{username}@example.com", first_name=first, last_name=last, neighbourhood=hood, city=city
                ),
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            users[username] = user

        items = {}
        for owner, cat_slug, title, desc, condition, days in ITEMS:
            category = Category.objects.get(slug=cat_slug)
            item, _ = Item.objects.get_or_create(
                owner=users[owner],
                title=title,
                defaults=dict(category=category, description=desc, condition=condition, max_loan_days=days),
            )
            items[title] = item

        today = timezone.localdate()
        if not Loan.objects.filter(borrower__username__in=usernames).exists():
            # A finished loan with reviews (builds trust scores)
            done = Loan.objects.create(
                item=items["Catan (base game)"], borrower=users["dev"], status=LoanStatus.RETURNED,
                start_date=today - timedelta(days=20), due_date=today - timedelta(days=14),
                returned_at=timezone.now() - timedelta(days=15), note="For a game night!",
            )
            Review.objects.create(loan=done, reviewer=users["asha"], reviewee=users["dev"], rating=5,
                                  comment="Returned early and in perfect shape.")
            Review.objects.create(loan=done, reviewer=users["dev"], reviewee=users["asha"], rating=5,
                                  comment="Super friendly, easy pickup.")
            # Currently borrowed
            Loan.objects.create(
                item=items["Bosch cordless drill"], borrower=users["asha"], status=LoanStatus.BORROWED,
                start_date=today - timedelta(days=2), due_date=today + timedelta(days=1),
                handed_over_at=timezone.now() - timedelta(days=2), note="Putting up shelves this weekend.",
            )
            # Pending requests waiting on Meera
            Loan.objects.create(
                item=items["Projector (1080p)"], borrower=users["vikram"],
                start_date=today + timedelta(days=1), due_date=today + timedelta(days=3),
                note="Cricket final screening on the terrace 🏏",
            )
            Loan.objects.create(
                item=items["Projector (1080p)"], borrower=users["dev"],
                start_date=today + timedelta(days=2), due_date=today + timedelta(days=4),
            )

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready. Log in as any of {', '.join(usernames)} with password: {DEMO_PASSWORD}"
        ))
