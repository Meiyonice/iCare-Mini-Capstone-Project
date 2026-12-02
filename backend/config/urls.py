from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from config.views import health

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/reports/", include("reports.urls")),
    path("api/disclosure/", include("disclosure.urls")),
    path("api/audit/", include("audit.urls")),
    path("api/security/", include("audit.urls_security")),
    path("api/announcements/", include("announcements.urls")),
    path("api/", include("accounts.urls_admin")),
]

if settings.DEBUG:
    # Development only: Django serves uploaded evidence files.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
