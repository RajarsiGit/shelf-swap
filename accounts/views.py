from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from .forms import ProfileForm, SignUpForm
from .models import User


def signup(request):
    if request.user.is_authenticated:
        return redirect("items:list")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Welcome to Shelf Swap! Start by listing something you can lend.")
        return redirect("items:create")
    return render(request, "accounts/signup.html", {"form": form})


def profile(request, username):
    member = get_object_or_404(User, username=username, is_active=True)
    items = member.items.active().with_availability().select_related("category")
    reviews = member.reviews_received.select_related("reviewer", "loan__item")[:10]
    return render(
        request,
        "accounts/profile.html",
        {"member": member, "items": items, "reviews": reviews, "trust": member.trust_summary()},
    )


@login_required
def edit_profile(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated.")
        return redirect(request.user.get_absolute_url())
    return render(request, "accounts/profile_form.html", {"form": form})
