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
    path("staff/conversations/", views.StaffConversationListView.as_view(),
         name="staff-conversations"),
    path("staff/conversations/<int:pk>/", views.StaffConversationDetailView.as_view(),
         name="staff-conversation"),
    # Assignment workflow (pool, claim, release, transfers).
    path("staff/capabilities/", views.StaffCapabilitiesView.as_view(), name="staff-capabilities"),
    path("staff/pool/", views.StaffPoolView.as_view(), name="staff-pool"),
    path("staff/recommended/", views.StaffRecommendedReportsView.as_view(),
         name="staff-recommended"),
    path("staff/transfers/", views.StaffTransferListCreateView.as_view(),
         name="staff-transfers"),
    path("staff/transfers/<int:pk>/<str:action>/", views.StaffTransferDecisionView.as_view(),
         name="staff-transfer-decision"),
    path("staff/", views.StaffReportListView.as_view(), name="staff-reports"),
    path("staff/<int:pk>/", views.StaffReportDetailView.as_view(), name="staff-report"),
    path("staff/<int:pk>/status/", views.StaffReportStatusView.as_view(), name="staff-status"),
    path("staff/<int:pk>/assign/", views.StaffReportAssignView.as_view(), name="staff-assign"),
    path("staff/<int:pk>/claim/", views.StaffClaimView.as_view(), name="staff-claim"),
    path("staff/<int:pk>/release/", views.StaffReleaseView.as_view(), name="staff-release"),
    path("staff/<int:pk>/transfer/", views.StaffTransferCreateView.as_view(), name="staff-transfer"),
    path("staff/<int:pk>/transfer-recipients/", views.StaffTransferRecipientsView.as_view(),
         name="staff-transfer-recipients"),
    path("staff/<int:pk>/assignment-history/", views.StaffAssignmentHistoryView.as_view(),
         name="staff-assignment-history"),
    path("staff/<int:pk>/request-update/", views.StaffRequestUpdateView.as_view(),
         name="staff-request-update"),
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
    path("personnel/", views.PersonnelDirectoryView.as_view(), name="personnel-directory"),
    path("track/<str:code>/", views.StudentReportTrackView.as_view(), name="track"),
    path("<int:pk>/messages/", views.StudentMessageView.as_view(), name="student-messages"),
    path("<int:pk>/", views.StudentReportDetailView.as_view(), name="student-report"),
    path("", views.StudentReportListCreateView.as_view(), name="student-reports"),
]
