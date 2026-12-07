from django.db import migrations

DEFAULT_CATEGORIES = [
    ("Books", "books"),
    ("Board games", "board-games"),
    ("Tools", "tools"),
    ("Electronics", "electronics"),
    ("Kitchen", "kitchen"),
    ("Outdoor & camping", "outdoor"),
    ("Sports", "sports"),
    ("Kids & toys", "kids"),
    ("Music", "music"),
    ("Other", "other"),
]


def add_categories(apps, schema_editor):
    Category = apps.get_model("items", "Category")
    for name, slug in DEFAULT_CATEGORIES:
        Category.objects.get_or_create(slug=slug, defaults={"name": name})


def remove_categories(apps, schema_editor):
    Category = apps.get_model("items", "Category")
    Category.objects.filter(slug__in=[slug for _, slug in DEFAULT_CATEGORIES], items__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("items", "0001_initial")]

    operations = [migrations.RunPython(add_categories, remove_categories)]
