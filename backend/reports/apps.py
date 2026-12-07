from django.apps import AppConfig
from django.db.models.signals import post_migrate


def sync_catalog(sender, **kwargs):
    """Keep the tag rows in step with ``reports.catalog``.

    The catalog is code, so migrating is what applies it. Existing rows are
    updated in place (historical reports keep pointing at them) and merchants
    removed from the catalog are only deactivated, never deleted.
    """
    from reports.catalog import CATEGORY_CATALOG
    from reports.models import Category

    for slug, name, icon, order, _departments in CATEGORY_CATALOG:
        Category.objects.update_or_create(
            slug=slug,
            defaults={"name": name, "icon": icon, "order": order, "is_active": True},
        )

    Category.objects.exclude(slug__in=[entry[0] for entry in CATEGORY_CATALOG]).update(
        is_active=False
    )


class ReportsConfig(AppConfig):
    name = "reports"

    def ready(self):
        post_migrate.connect(sync_catalog, sender=self)
