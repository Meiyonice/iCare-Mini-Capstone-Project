from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from config.views import health, serve_media

# The built-in admin is deliberately named "Django administration" so nobody
# mistakes it for the iCare dashboard (the separate React app). Only Django
# superusers can sign in; see config/admin_site.py.
admin.site.site_header = "iCare — Django administration"
admin.site.site_title = "iCare — Django administration"
admin.site.index_title = "Django administration"

urlpatterns = [
    # Django's built-in administration site (superusers only).
    path("admin/", admin.site.urls),
    # Readable alias for the same site. Kept as a redirect so there is only one
    # admin URL namespace and every link inside the site stays on /admin/.
    path(
        "django-admin/",
        RedirectView.as_view(url="/admin/", permanent=False),
        name="django-admin",
    ),
    path("api/health/", health, name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/reports/", include("reports.urls")),
    path("api/exports/", include("reports.urls_exports")),
    path("api/audit/", include("audit.urls")),
    path("api/security/", include("audit.urls_security")),
    path("api/announcements/", include("announcements.urls")),
    path("api/", include("accounts.urls_admin")),
]

if settings.DEBUG:
    # Development only, and deliberately narrow: avatars are served, evidence is
    # not. Django's static() helper would expose every upload without a token.
    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve_media, name="media"),
    ]
