from datetime import timedelta

from django.core import mail
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from items.models import Category, Item

from .forms import LoanRequestForm
from .models import InvalidTransition, Loan, LoanStatus, Review


class LoanTestMixin:
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("owner", "owner@example.com", "pw-123456!", first_name="Olivia")
        cls.borrower = User.objects.create_user("borrower", "borrower@example.com", "pw-123456!", first_name="Ben")
        cls.other = User.objects.create_user("other", "other@example.com", "pw-123456!", first_name="Ola")
        cls.category = Category.objects.get(slug="books")
        cls.item = Item.objects.create(owner=cls.owner, title="Dune", category=cls.category, max_loan_days=14)

    def make_loan(self, borrower=None, status=LoanStatus.REQUESTED, **kwargs):
        today = timezone.localdate()
        return Loan.objects.create(
            item=self.item,
            borrower=borrower or self.borrower,
            status=status,
            start_date=kwargs.pop("start_date", today),
            due_date=kwargs.pop("due_date", today + timedelta(days=7)),
            **kwargs,
        )


class LoanStateMachineTests(LoanTestMixin, TestCase):
    def test_happy_path(self):
        loan = self.make_loan()
        loan.transition("approve", self.owner)
        self.assertEqual(loan.status, LoanStatus.APPROVED)
        self.assertIsNotNone(loan.decided_at)

        loan.transition("hand_over", self.owner)
        self.assertEqual(loan.status, LoanStatus.BORROWED)
        self.assertFalse(Item.objects.with_availability().get(pk=self.item.pk).is_available)

        loan.transition("mark_returned", self.owner)
        self.assertEqual(loan.status, LoanStatus.RETURNED)
        self.assertTrue(loan.returned_on_time)
        self.assertTrue(Item.objects.with_availability().get(pk=self.item.pk).is_available)

    def test_only_owner_can_approve(self):
        loan = self.make_loan()
        with self.assertRaises(PermissionDenied):
            loan.transition("approve", self.borrower)
        with self.assertRaises(PermissionDenied):
            loan.transition("approve", self.other)

    def test_only_borrower_can_cancel(self):
        loan = self.make_loan()
        with self.assertRaises(PermissionDenied):
            loan.transition("cancel", self.owner)
        loan.transition("cancel", self.borrower)
        self.assertEqual(loan.status, LoanStatus.CANCELLED)

    def test_cannot_skip_states(self):
        loan = self.make_loan()
        with self.assertRaises(InvalidTransition):
            loan.transition("mark_returned", self.owner)
        with self.assertRaises(InvalidTransition):
            loan.transition("hand_over", self.owner)

    def test_cannot_cancel_after_handover(self):
        loan = self.make_loan(status=LoanStatus.BORROWED)
        with self.assertRaises(InvalidTransition):
            loan.transition("cancel", self.borrower)

    def test_approve_auto_declines_other_pending_requests(self):
        first = self.make_loan()
        second = self.make_loan(borrower=self.other)
        declined = first.transition("approve", self.owner)
        self.assertEqual([loan.pk for loan in declined], [second.pk])
        second.refresh_from_db()
        self.assertEqual(second.status, LoanStatus.DECLINED)

    def test_cannot_approve_when_item_already_promised(self):
        self.make_loan(borrower=self.other, status=LoanStatus.BORROWED)
        loan = self.make_loan()
        with self.assertRaises(InvalidTransition):
            loan.transition("approve", self.owner)

    def test_allowed_actions(self):
        loan = self.make_loan()
        self.assertEqual([a for a, _ in loan.allowed_actions(self.owner)], ["approve", "decline"])
        self.assertEqual([a for a, _ in loan.allowed_actions(self.borrower)], ["cancel"])
        self.assertEqual(loan.allowed_actions(self.other), [])


class LoanConstraintTests(LoanTestMixin, TestCase):
    def test_db_blocks_two_active_loans_per_item(self):
        self.make_loan(status=LoanStatus.APPROVED)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_loan(borrower=self.other, status=LoanStatus.BORROWED)

    def test_db_blocks_duplicate_pending_request(self):
        self.make_loan()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_loan()

    def test_db_blocks_due_before_start(self):
        today = timezone.localdate()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_loan(start_date=today, due_date=today - timedelta(days=1))

    def test_review_once_per_loan(self):
        loan = self.make_loan(status=LoanStatus.RETURNED)
        Review.objects.create(loan=loan, reviewer=self.owner, reviewee=self.borrower, rating=5)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Review.objects.create(loan=loan, reviewer=self.owner, reviewee=self.borrower, rating=4)


class LoanRequestFormTests(LoanTestMixin, TestCase):
    def form(self, start_offset, due_offset):
        today = timezone.localdate()
        return LoanRequestForm(
            data={
                "start_date": today + timedelta(days=start_offset),
                "due_date": today + timedelta(days=due_offset),
                "note": "",
            },
            item=self.item,
        )

    def test_valid(self):
        self.assertTrue(self.form(1, 5).is_valid())

    def test_start_in_past(self):
        self.assertIn("start_date", self.form(-1, 3).errors)

    def test_due_before_start(self):
        self.assertIn("due_date", self.form(3, 1).errors)

    def test_longer_than_owner_allows(self):
        self.assertIn("due_date", self.form(0, 30).errors)


class LoanViewTests(LoanTestMixin, TestCase):
    def test_request_flow_sends_email(self):
        self.client.force_login(self.borrower)
        today = timezone.localdate()
        resp = self.client.post(
            reverse("loans:request", args=[self.item.pk]),
            {"start_date": today, "due_date": today + timedelta(days=3), "note": "Please!"},
        )
        loan = Loan.objects.get()
        self.assertRedirects(resp, loan.get_absolute_url())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Dune", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ["owner@example.com"])

    def test_cannot_borrow_own_item(self):
        self.client.force_login(self.owner)
        today = timezone.localdate()
        self.client.post(
            reverse("loans:request", args=[self.item.pk]),
            {"start_date": today, "due_date": today + timedelta(days=3)},
        )
        self.assertFalse(Loan.objects.exists())

    def test_strangers_cannot_see_loan(self):
        loan = self.make_loan()
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(loan.get_absolute_url()).status_code, 404)

    def test_owner_approves_via_view(self):
        loan = self.make_loan()
        self.client.force_login(self.owner)
        self.client.post(reverse("loans:action", args=[loan.pk, "approve"]))
        loan.refresh_from_db()
        self.assertEqual(loan.status, LoanStatus.APPROVED)
        self.assertEqual(mail.outbox[-1].to, ["borrower@example.com"])

    def test_borrower_cannot_approve_via_view(self):
        loan = self.make_loan()
        self.client.force_login(self.borrower)
        self.client.post(reverse("loans:action", args=[loan.pk, "approve"]))
        loan.refresh_from_db()
        self.assertEqual(loan.status, LoanStatus.REQUESTED)

    def test_actions_require_post(self):
        loan = self.make_loan()
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("loans:action", args=[loan.pk, "approve"])).status_code, 405)

    def test_message_thread(self):
        loan = self.make_loan()
        self.client.force_login(self.borrower)
        self.client.post(reverse("loans:message", args=[loan.pk]), {"body": "Can I pick it up at 6?"})
        self.assertEqual(loan.messages.count(), 1)
        self.assertEqual(mail.outbox[-1].to, ["owner@example.com"])

    def test_review_only_after_return(self):
        loan = self.make_loan(status=LoanStatus.BORROWED)
        self.client.force_login(self.owner)
        self.client.post(reverse("loans:review", args=[loan.pk]), {"rating": 5})
        self.assertFalse(Review.objects.exists())

        loan.status = LoanStatus.RETURNED
        loan.save()
        self.client.post(reverse("loans:review", args=[loan.pk]), {"rating": 5, "comment": "Great"})
        review = Review.objects.get()
        self.assertEqual(review.reviewee, self.borrower)

    def test_detail_and_list_render(self):
        loan = self.make_loan()
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(loan.get_absolute_url()), "Approve request")
        self.assertContains(self.client.get(reverse("loans:list") + "?tab=lending"), "Dune")


class TrustScoreTests(LoanTestMixin, TestCase):
    def test_new_member(self):
        self.assertIsNone(self.borrower.trust_summary().score)

    def test_blends_ratings_and_on_time_returns(self):
        today = timezone.localdate()
        loan = self.make_loan(
            status=LoanStatus.RETURNED,
            start_date=today - timedelta(days=10),
            due_date=today - timedelta(days=5),
            returned_at=timezone.now() - timedelta(days=6),
        )
        Review.objects.create(loan=loan, reviewer=self.owner, reviewee=self.borrower, rating=4)
        trust = self.borrower.trust_summary()
        self.assertEqual(trust.on_time_rate, 1.0)
        self.assertEqual(trust.avg_rating, 4.0)
        self.assertEqual(trust.score, 4.5)  # (4 + 1.0*5) / 2


class ReminderCommandTests(LoanTestMixin, TestCase):
    def test_reminders_sent_once_per_day(self):
        today = timezone.localdate()
        self.make_loan(status=LoanStatus.BORROWED, start_date=today - timedelta(days=3), due_date=today + timedelta(days=1))
        call_command("send_loan_reminders", stdout=open("/dev/null", "w"))
        call_command("send_loan_reminders", stdout=open("/dev/null", "w"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("due back", mail.outbox[0].subject)

    def test_overdue_reminder(self):
        today = timezone.localdate()
        loan = self.make_loan(status=LoanStatus.BORROWED, start_date=today - timedelta(days=9), due_date=today - timedelta(days=2))
        self.assertTrue(loan.is_overdue)
        self.assertEqual(loan.days_overdue, 2)
        call_command("send_loan_reminders", stdout=open("/dev/null", "w"))
        self.assertIn("overdue", mail.outbox[0].subject)
