from django.contrib.admin.apps import AdminConfig


class SuperuserAdminConfig(AdminConfig):
    """Make ``admin.site`` use the superuser-only site (config/admin_site.py)."""

    default_site = "config.admin_site.SuperuserAdminSite"
