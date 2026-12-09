from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path

from config.views import health, serve_media

# The Django admin is iCare's own back office, so its pages name iCare instead
# of using Django's default wording.
admin.site.site_header = "iCare Administration"
admin.site.site_title = "iCare Administration"
admin.site.index_title = "iCare administration"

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
