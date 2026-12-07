from datetime import timedelta

from django import forms
from django.utils import timezone

from .models import Loan, Message, Review


class DateInput(forms.DateInput):
    input_type = "date"


class LoanRequestForm(forms.ModelForm):
    class Meta:
        model = Loan
        fields = ("start_date", "due_date", "note")
        labels = {"start_date": "Pick up on", "due_date": "Return by"}
        widgets = {
            "start_date": DateInput(),
            "due_date": DateInput(),
            "note": forms.Textarea(attrs={"rows": 3, "placeholder": "Say hi and mention what you need it for."}),
        }

    def __init__(self, *args, item, **kwargs):
        self.item = item
        super().__init__(*args, **kwargs)
        today = timezone.localdate()
        if not self.is_bound:
            self.initial.setdefault("start_date", today)
            self.initial.setdefault("due_date", today + timedelta(days=min(7, item.max_loan_days)))
        self.fields["due_date"].help_text = f"Up to {item.max_loan_days} days."

    def clean(self):
        cleaned = super().clean()
        start, due = cleaned.get("start_date"), cleaned.get("due_date")
        today = timezone.localdate()
        if start and start < today:
            self.add_error("start_date", "Pick-up date can't be in the past.")
        if start and start > today + timedelta(days=60):
            self.add_error("start_date", "Please request no more than 60 days ahead.")
        if start and due:
            if due < start:
                self.add_error("due_date", "Return date must be on or after the pick-up date.")
            elif (due - start).days > self.item.max_loan_days:
                self.add_error("due_date", f"The owner lends this for at most {self.item.max_loan_days} days.")
        return cleaned


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ("body",)
        labels = {"body": ""}
        widgets = {"body": forms.Textarea(attrs={"rows": 2, "placeholder": "Write a message…"})}


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(
        choices=[(i, "★" * i) for i in range(5, 0, -1)], coerce=int, widget=forms.RadioSelect
    )

    class Meta:
        model = Review
        fields = ("rating", "comment")
        widgets = {"comment": forms.Textarea(attrs={"rows": 2, "placeholder": "Optional: how did it go?"})}
