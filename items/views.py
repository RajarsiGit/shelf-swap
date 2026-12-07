from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from loans.forms import LoanRequestForm
from loans.models import Loan, LoanStatus

from .forms import ItemFilterForm, ItemForm
from .models import Item


def item_list(request):
    form = ItemFilterForm(request.GET or None)
    items = Item.objects.active().with_availability().select_related("owner", "category")

    if form.is_valid():
        data = form.cleaned_data
        items = items.search(data["q"]).near(neighbourhood=data["neighbourhood"])
        if data["category"]:
            items = items.filter(category=data["category"])
        if data["available"]:
            items = items.filter(is_on_loan=False)

    paginator = Paginator(items, settings.SHELF_SWAP["ITEMS_PER_PAGE"])
    page = paginator.get_page(request.GET.get("page"))

    # Keep filters when paginating.
    params = request.GET.copy()
    params.pop("page", None)
    return render(
        request,
        "items/item_list.html",
        {"form": form, "page": page, "querystring": params.urlencode()},
    )


def item_detail(request, pk):
    item = get_object_or_404(
        Item.objects.with_availability().select_related("owner", "category"), pk=pk
    )
    is_owner = request.user.is_authenticated and item.owner_id == request.user.pk
    if not item.is_active and not is_owner:
        return render(request, "items/item_unavailable.html", {"item": item}, status=404)

    context = {"item": item, "is_owner": is_owner, "owner_trust": item.owner.trust_summary()}

    if request.user.is_authenticated and not is_owner:
        context["existing_request"] = Loan.objects.filter(
            item=item, borrower=request.user, status__in=[LoanStatus.REQUESTED, LoanStatus.APPROVED, LoanStatus.BORROWED]
        ).first()
        if not context["existing_request"]:
            context["request_form"] = LoanRequestForm(item=item)

    if is_owner:
        context["loans"] = item.loans.select_related("borrower")[:20]

    return render(request, "items/item_detail.html", context)


@login_required
def item_create(request):
    form = ItemForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.owner = request.user
        item.save()
        messages.success(request, f"“{item.title}” is now on your shelf.")
        return redirect(item)
    return render(request, "items/item_form.html", {"form": form, "is_new": True})


@login_required
def item_update(request, pk):
    item = get_object_or_404(Item, pk=pk, owner=request.user)
    form = ItemForm(request.POST or None, request.FILES or None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Item updated.")
        return redirect(item)
    return render(request, "items/item_form.html", {"form": form, "item": item, "is_new": False})


@login_required
@require_POST
def item_toggle_active(request, pk):
    item = get_object_or_404(Item, pk=pk, owner=request.user)
    if item.is_active and item.active_loan:
        messages.error(request, "You can't hide an item while it's lent out or promised to someone.")
        return redirect(item)
    item.is_active = not item.is_active
    item.save(update_fields=["is_active", "updated_at"])
    messages.info(request, "Item is visible again." if item.is_active else "Item hidden from browsing.")
    return redirect(item)


@login_required
def my_items(request):
    items = request.user.items.with_availability().select_related("category")
    return render(request, "items/my_items.html", {"items": items})
