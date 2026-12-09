from django.urls import path

from reports import views, views_admin

app_name = "reports"

urlpatterns = [
    # shared
    path("categories/", views.CategoryListView.as_view(), name="categories"),
    # Administrator-only tag routing (before the lookups that take a slug).
    path("categories/manage/", views_admin.TagRoutingView.as_view(), name="tag-routing"),
    path("categories/manage/<slug:slug>/", views_admin.TagRoutingDetailView.as_view(),
         name="tag-routing-detail"),
    path("departments/", views.DepartmentListView.as_view(), name="departments"),
    path("stats/", views_admin.ReportStatsView.as_view(), name="stats"),
    path("analytics/", views.StaffAnalyticsView.as_view(), name="analytics"),
    path("overview/", views_admin.OversightOverviewView.as_view(), name="overview"),
    path("attachments/<int:pk>/", views.AttachmentDownloadView.as_view(), name="attachment"),
    # staff (must be listed before the <int:pk> routes)
    path("staff/conversations/", views.StaffConversationListView.as_view(),
         name="staff-conversations"),
    path("staff/conversations/<int:pk>/", views.StaffConversationDetailView.as_view(),
         name="staff-conversation"),
    path("staff/capabilities/", views.StaffCapabilitiesView.as_view(), name="staff-capabilities"),
    # Department coordination.
    path("staff/coordination/", views.StaffCoordinationListView.as_view(),
         name="staff-coordination"),
    path("staff/coordination/<int:pk>/<str:action>/", views.StaffCoordinationDecisionView.as_view(),
         name="staff-coordination-decision"),
    path("staff/", views.StaffReportListView.as_view(), name="staff-reports"),
    path("staff/<int:pk>/", views.StaffReportDetailView.as_view(), name="staff-report"),
    path("staff/<int:pk>/status/", views.StaffReportStatusView.as_view(), name="staff-status"),
    path("staff/<int:pk>/priority/", views.StaffReportPriorityView.as_view(),
         name="staff-priority"),
    path("staff/<int:pk>/coordination/", views.StaffReportCoordinationView.as_view(),
         name="staff-report-coordination"),
    path("staff/<int:pk>/messages/", views.StaffMessageView.as_view(), name="staff-messages"),
    path("staff/<int:pk>/history/", views.StaffReportHistoryView.as_view(), name="staff-history"),
    # student
    path("<int:pk>/messages/", views.StudentMessageView.as_view(), name="student-messages"),
    path("<int:pk>/", views.StudentReportDetailView.as_view(), name="student-report"),
    path("", views.StudentReportListCreateView.as_view(), name="student-reports"),
]
