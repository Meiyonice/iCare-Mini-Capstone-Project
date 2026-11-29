from django.urls import path

from audit import views

app_name = "audit"

urlpatterns = [
    path("", views.AuditLogListView.as_view(), name="logs"),
]
