from django.urls import path

from reports import views, views_admin

app_name = "reports"

urlpatterns = [
    # shared
    path("categories/", views.CategoryListView.as_view(), name="categories"),
    path("lookup/", views.AnonymousLookupView.as_view(), name="lookup"),
    path("stats/", views_admin.ReportStatsView.as_view(), name="stats"),
    path("coordinator/overview/", views_admin.CoordinatorOverviewView.as_view(),
         name="coordinator-overview"),
    path("staff/categories/", views_admin.CategoryManageView.as_view(), name="category-manage"),
    path("staff/categories/<int:pk>/", views_admin.CategoryManageDetailView.as_view(),
         name="category-manage-detail"),
    path("attachments/<int:pk>/", views.AttachmentDownloadView.as_view(), name="attachment"),
    # staff (must be listed before the <int:pk> routes)
    path("staff/", views.StaffReportListView.as_view(), name="staff-reports"),
    path("staff/<int:pk>/", views.StaffReportDetailView.as_view(), name="staff-report"),
    path("staff/<int:pk>/status/", views.StaffReportStatusView.as_view(), name="staff-status"),
    path("staff/<int:pk>/assign/", views.StaffReportAssignView.as_view(), name="staff-assign"),
    path("staff/<int:pk>/acknowledge/", views.StaffReportAcknowledgeView.as_view(),
         name="staff-acknowledge"),
    path("staff/<int:pk>/priority/", views.StaffReportPriorityView.as_view(),
         name="staff-priority"),
    path("staff/<int:pk>/recommendations/", views.StaffReportRecommendationsView.as_view(),
         name="staff-recommendations"),
    path("staff/<int:pk>/involved/", views.StaffReportInvolvedView.as_view(), name="staff-involved"),
    path("staff/<int:pk>/messages/", views.StaffMessageView.as_view(), name="staff-messages"),
    path("staff/<int:pk>/history/", views.StaffReportHistoryView.as_view(), name="staff-history"),
    # student
    path("track/<str:code>/", views.StudentReportTrackView.as_view(), name="track"),
    path("<int:pk>/messages/", views.StudentMessageView.as_view(), name="student-messages"),
    path("<int:pk>/", views.StudentReportDetailView.as_view(), name="student-report"),
    path("", views.StudentReportListCreateView.as_view(), name="student-reports"),
]
