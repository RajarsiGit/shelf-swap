from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from items.models import Item

from . import notifications
from .forms import LoanRequestForm, MessageForm, ReviewForm
from .models import TRANSITIONS, Loan, LoanStatus


def _get_loan_for(user, pk) -> Loan:
    loan = get_object_or_404(Loan.objects.select_related("item__owner", "item__category", "borrower"), pk=pk)
    if not loan.is_party(user):
        raise Http404  # don't reveal that the loan exists
    return loan


@login_required
@require_POST
def request_loan(request, item_pk):
    item = get_object_or_404(
        Item.objects.with_availability().select_related("owner", "category"), pk=item_pk, is_active=True
    )
    if item.owner_id == request.user.pk:
        messages.error(request, "You can't borrow your own item.")
        return redirect(item)

    form = LoanRequestForm(request.POST, item=item)
    if not form.is_valid():
        # Re-render the item page with errors in place.
        return render(
            request,
            "items/item_detail.html",
            {"item": item, "is_owner": False, "request_form": form, "owner_trust": item.owner.trust_summary()},
            status=400,
        )

    loan = form.save(commit=False)
    loan.item = item
    loan.borrower = request.user
    try:
        with transaction.atomic():
            loan.save()
    except IntegrityError:
        messages.warning(request, "You already have a pending request for this item.")
        return redirect(item)

    notifications.loan_requested(loan)
    messages.success(request, f"Request sent to {item.owner.display_name}. You'll get an email when they reply.")
    return redirect(loan)


@login_required
def loan_list(request):
    tab = request.GET.get("tab", "borrowing")
    base = Loan.objects.select_related("item__owner", "borrower")
    if tab == "lending":
        loans = base.filter(item__owner=request.user)
    else:
        tab = "borrowing"
        loans = base.filter(borrower=request.user)

    show = request.GET.get("show", "open")
    if show == "open":
        loans = loans.open()
    return render(request, "loans/loan_list.html", {"loans": loans, "tab": tab, "show": show})


@login_required
def loan_detail(request, pk):
    loan = _get_loan_for(request.user, pk)
    already_reviewed = loan.reviews.filter(reviewer=request.user).exists()
    context = {
        "loan": loan,
        "is_owner": loan.item.owner_id == request.user.pk,
        "other": loan.other_party(request.user),
        "actions": loan.allowed_actions(request.user),
        "thread": loan.messages.select_related("sender"),
        "message_form": MessageForm(),
        "reviews": loan.reviews.select_related("reviewer"),
        "review_form": ReviewForm() if loan.status == LoanStatus.RETURNED and not already_reviewed else None,
    }
    return render(request, "loans/loan_detail.html", context)


@login_required
@require_POST
def loan_action(request, pk, action):
    loan = _get_loan_for(request.user, pk)
    if action not in TRANSITIONS:
        raise Http404
    try:
        auto_declined = loan.transition(action, request.user)
    except PermissionDenied as exc:
        messages.error(request, str(exc))
    except (ValidationError, IntegrityError) as exc:
        msg = exc.messages[0] if isinstance(exc, ValidationError) else "This item is already promised to someone else."
        messages.error(request, msg)
    else:
        notifications.loan_transitioned(loan, action, request.user, auto_declined)
        messages.success(request, f"Loan is now {loan.get_status_display().lower()}.")
        if auto_declined:
            messages.info(request, f"{len(auto_declined)} other pending request(s) were declined automatically.")
    return redirect(loan)


@login_required
@require_POST
def post_message(request, pk):
    loan = _get_loan_for(request.user, pk)
    form = MessageForm(request.POST)
    if form.is_valid():
        msg = form.save(commit=False)
        msg.loan = loan
        msg.sender = request.user
        msg.save()
        notifications.new_message(msg)
    else:
        messages.error(request, "Message can't be empty.")
    return redirect(f"{loan.get_absolute_url()}#thread")


@login_required
@require_POST
def post_review(request, pk):
    loan = _get_loan_for(request.user, pk)
    if loan.status != LoanStatus.RETURNED:
        messages.error(request, "You can leave a review once the item is returned.")
        return redirect(loan)

    form = ReviewForm(request.POST)
    if form.is_valid():
        review = form.save(commit=False)
        review.loan = loan
        review.reviewer = request.user
        review.reviewee = loan.other_party(request.user)
        try:
            with transaction.atomic():
                review.save()
        except IntegrityError:
            messages.warning(request, "You've already reviewed this loan.")
        else:
            messages.success(request, "Thanks for the review!")
    else:
        messages.error(request, "Please choose a star rating.")
    return redirect(loan)
