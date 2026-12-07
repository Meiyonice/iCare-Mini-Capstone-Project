from django.urls import path

from reports import views_exports

app_name = "exports"

urlpatterns = [
    path("options/", views_exports.ExportOptionsView.as_view(), name="options"),
    path("preview/", views_exports.ExportPreviewView.as_view(), name="preview"),
    path("history/", views_exports.ExportAuditView.as_view(), name="history"),
    path("download/", views_exports.ExportDownloadView.as_view(), name="download"),
]
