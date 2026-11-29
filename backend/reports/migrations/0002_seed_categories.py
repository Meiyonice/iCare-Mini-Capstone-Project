from django.db import migrations

# icon keys map to the marks used in the Figma report lists
CATEGORIES = [
    ("Bullying", "bullying", "megaphone", 1),
    ("Harassment", "harassment", "megaphone", 2),
    ("Discrimination", "discrimination", "people", 3),
    ("Violence or Threats", "violence-or-threats", "alert", 4),
    ("Academic Concerns", "academic-concerns", "chat", 5),
    ("Teacher or Personnel Concerns", "personnel-concerns", "chat", 6),
    ("Facility and Safety Concerns", "facility-safety", "alert", 7),
    ("Other School-Related Concerns", "other", "chat", 8),
]


def seed(apps, schema_editor):
    Category = apps.get_model("reports", "Category")
    for name, slug, icon, order in CATEGORIES:
        Category.objects.update_or_create(
            slug=slug, defaults={"name": name, "icon": icon, "order": order}
        )


def unseed(apps, schema_editor):
    Category = apps.get_model("reports", "Category")
    Category.objects.filter(slug__in=[slug for _, slug, _, _ in CATEGORIES]).delete()


class Migration(migrations.Migration):
    dependencies = [("reports", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
