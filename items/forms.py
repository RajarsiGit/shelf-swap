from django import forms

from .models import Category, Item


class ItemForm(forms.ModelForm):
    class Meta:
        model = Item
        fields = ("title", "category", "description", "condition", "image", "max_loan_days", "is_active")
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and hasattr(image, "size") and image.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Please upload an image smaller than 5 MB.")
        return image


class ItemFilterForm(forms.Form):
    q = forms.CharField(required=False, label="Search", widget=forms.TextInput(attrs={"placeholder": "Search books, tools, games…"}))
    category = forms.ModelChoiceField(
        queryset=Category.objects.all(), required=False, empty_label="All categories", to_field_name="slug"
    )
    neighbourhood = forms.CharField(required=False, widget=forms.TextInput(attrs={"placeholder": "Neighbourhood"}))
    available = forms.BooleanField(required=False, label="Available now")
