"""
Daily reminder job. Schedule it once a day, e.g. with cron:

    0 9 * * *  cd /app && python manage.py send_loan_reminders

* Borrowers get a heads-up N days before the due date (SHELF_SWAP["REMINDER_DAYS_BEFORE"]).
* Overdue borrowers get one nudge per day.
`last_reminder_on` makes the job idempotent if it runs twice in a day.
"""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from loans import notifications
from loans.models import Loan, LoanStatus


class Command(BaseCommand):
    help = "Email borrowers whose loans are due soon or overdue."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="List who would be emailed without sending.")

    def handle(self, *args, dry_run=False, **options):
        today = timezone.localdate()
        due_soon_date = today + timedelta(days=settings.SHELF_SWAP["REMINDER_DAYS_BEFORE"])

        loans = (
            Loan.objects.filter(status=LoanStatus.BORROWED)
            .filter(Q(due_date=due_soon_date) | Q(due_date__lt=today))
            .exclude(last_reminder_on=today)
            .select_related("item", "borrower")
        )

        count = 0
        for loan in loans:
            overdue = loan.due_date < today
            label = "OVERDUE" if overdue else "due soon"
            self.stdout.write(f"{label:9} {loan.item.title} → {loan.borrower.email} (due {loan.due_date})")
            count += 1
            if dry_run:
                continue
            notifications.reminder(loan, overdue=overdue)
            loan.last_reminder_on = today
            loan.save(update_fields=["last_reminder_on"])

        verb = "Would send" if dry_run else "Sent"
        self.stdout.write(self.style.SUCCESS(f"{verb} {count} reminder(s)."))
