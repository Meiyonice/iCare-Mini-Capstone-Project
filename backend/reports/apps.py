from django.apps import AppConfig
from django.db.models.signals import post_migrate


def sync_catalog(sender, **kwargs):
    """Keep the tag rows in step with ``reports.catalog``.

    The catalog is code, so migrating is what applies it. Existing rows are
    updated in place (historical reports keep pointing at them) and tags
    removed from the catalog are only deactivated, never deleted.

    Routing is seeded once per tag: a tag that already has stored offices keeps
    them, because an administrator may have changed the assignment after the
    first migrate. Re-seeding would silently undo that decision.
    """
    from reports.catalog import CATEGORY_CATALOG
    from reports.models import Category, CategoryDepartment

    for slug, name, icon, order, departments in CATEGORY_CATALOG:
        category, _ = Category.objects.update_or_create(
            slug=slug,
            defaults={"name": name, "icon": icon, "order": order, "is_active": True},
        )
        if category.routing.exists():
            continue
        CategoryDepartment.objects.bulk_create(
            [
                CategoryDepartment(
                    category=category, department=code, position=index
                )
                for index, code in enumerate(departments)
            ]
        )

    Category.objects.exclude(slug__in=[entry[0] for entry in CATEGORY_CATALOG]).update(
        is_active=False
    )


class ReportsConfig(AppConfig):
    name = "reports"
    verbose_name = "iCare reports"

    def ready(self):
        post_migrate.connect(sync_catalog, sender=self)
