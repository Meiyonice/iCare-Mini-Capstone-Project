from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path

from config.views import health, serve_media

urlpatterns = [
    path("admin/", admin.site.urls),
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
