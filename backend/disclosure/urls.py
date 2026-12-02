from django.urls import path

from disclosure import views

app_name = "disclosure"

urlpatterns = [
    path("requests/", views.DisclosureRequestListView.as_view(), name="requests"),
    path("requests/<int:pk>/", views.DisclosureRequestDetailView.as_view(), name="request"),
    path("requests/<int:pk>/approve/", views.DisclosureApproveView.as_view(), name="approve"),
    path("requests/<int:pk>/deny/", views.DisclosureDenyView.as_view(), name="deny"),
    path("requests/<int:pk>/revoke/", views.DisclosureRevokeView.as_view(), name="revoke"),
    path("requests/<int:pk>/identity/", views.DisclosureIdentityView.as_view(), name="identity"),
    path("report/<int:report_id>/", views.ReportDisclosureStatusView.as_view(), name="report-status"),
]
