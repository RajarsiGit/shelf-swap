"""Email notifications. Kept out of models so the state machine stays pure.

All sends use fail_silently=True: a flaky mail server should never break a
borrow request. Swap this module for a task queue (Celery/RQ) later if needed.
"""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)

SUBJECTS = {
    "requested": "New borrow request for “{item}”",
    "approve": "Your request for “{item}” was approved",
    "decline": "Your request for “{item}” was declined",
    "cancel": "{actor} cancelled their request for “{item}”",
    "hand_over": "You've picked up “{item}” — due back {due}",
    "mark_returned": "Thanks for returning “{item}”",
    "message": "New message about “{item}”",
    "reminder_due": "Reminder: “{item}” is due back {due}",
    "reminder_overdue": "“{item}” is overdue",
}


def _send(event: str, loan, recipient, actor=None, extra=None):
    if not recipient.email:
        return
    context = {
        "event": event,
        "loan": loan,
        "item": loan.item,
        "recipient": recipient,
        "actor": actor,
        "url": f"{settings.SITE_URL}{loan.get_absolute_url()}",
        **(extra or {}),
    }
    subject = SUBJECTS[event].format(
        item=loan.item.title,
        actor=actor.display_name if actor else "",
        due=loan.due_date.strftime("%d %b"),
    )
    body = render_to_string("loans/email/notification.txt", context)
    sent = send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient.email], fail_silently=True)
    if not sent:
        logger.warning("Email '%s' to %s was not sent", event, recipient.email)


def loan_requested(loan):
    _send("requested", loan, loan.item.owner, actor=loan.borrower)


def loan_transitioned(loan, action, actor, auto_declined=()):
    recipient = loan.other_party(actor)
    _send(action, loan, recipient, actor=actor)
    for other in auto_declined:
        _send("decline", other, other.borrower, actor=actor, extra={"auto": True})


def new_message(message):
    loan = message.loan
    _send("message", loan, loan.other_party(message.sender), actor=message.sender, extra={"message": message})


def reminder(loan, overdue: bool):
    _send("reminder_overdue" if overdue else "reminder_due", loan, loan.borrower)
