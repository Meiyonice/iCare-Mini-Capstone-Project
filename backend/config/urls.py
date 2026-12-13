from django.contrib import admin
from django.urls import include, path, re_path

from config.views import health, serve_media

# The built-in admin is deliberately named "Django administration" so nobody
# mistakes it for the iCare dashboard (the separate React app). Only Django
# superusers can sign in; see config/admin_site.py.
admin.site.site_header = "iCare — Django administration"
admin.site.site_title = "iCare — Django administration"
admin.site.index_title = "Django administration"

urlpatterns = [
    # Django's built-in administration site (superusers only). It deliberately
    # does not live at /admin/: that name belongs to the iCare dashboard's
    # administrator view, and a second meaning would send administrators to the
    # raw back office by mistake.
    path("django-admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/reports/", include("reports.urls")),
    path("api/exports/", include("reports.urls_exports")),
    path("api/audit/", include("audit.urls")),
    path("api/security/", include("audit.urls_security")),
    path("api/announcements/", include("announcements.urls")),
    path("api/", include("accounts.urls_admin")),
    # Profile pictures are the one media file a browser may fetch by URL, and
    # the view rejects everything outside avatars/, so evidence never bypasses
    # the permission-checked attachment endpoint. Mounted in production as well
    # as development: a plain host has no Nginx to serve it, and the view already
    # applies the same allowlist either way.
    re_path(r"^media/(?P<path>.*)$", serve_media, name="media"),
]
