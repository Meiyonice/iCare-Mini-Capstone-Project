from django.urls import path

from accounts import views_admin

app_name = "accounts-manage"

urlpatterns = [
    path("manage/users/", views_admin.ManagedUserListView.as_view(), name="users"),
    path("manage/users/<int:pk>/", views_admin.ManagedUserDetailView.as_view(), name="user"),
    path("manage/users/<int:pk>/restore/", views_admin.ManagedUserRestoreView.as_view(), name="user-restore"),
    # Resend (POST) or cancel (DELETE) the invitation for a pending account.
    path(
        "manage/users/<int:pk>/invitation/",
        views_admin.ManagedUserInvitationView.as_view(),
        name="user-invitation",
    ),
    path("manage/students/", views_admin.StudentAccessListView.as_view(), name="students"),
    path("manage/personnel/", views_admin.PersonnelListView.as_view(), name="personnel"),
    path("manage/departments/", views_admin.DepartmentDirectoryView.as_view(), name="departments"),
    path("manage/change-requests/", views_admin.ProfileChangeRequestListView.as_view(), name="change-requests"),
    path(
        "manage/change-requests/<int:pk>/decision/",
        views_admin.ProfileChangeRequestDecisionView.as_view(),
        name="change-request-decision",
    ),
    path("manage/settings/", views_admin.SystemSettingsView.as_view(), name="settings"),
    path("system/metrics/", views_admin.SystemMetricsView.as_view(), name="system-metrics"),
    path("notifications/", views_admin.NotificationListView.as_view(), name="notifications"),
    path("notifications/unread-count/", views_admin.NotificationUnreadCountView.as_view(), name="notifications-unread-count"),
    path("notifications/read-all/", views_admin.NotificationReadAllView.as_view(), name="notifications-read-all"),
    # The phone registers (POST) or releases (DELETE) its push token here.
    path("notifications/device/", views_admin.PushDeviceView.as_view(), name="notifications-device"),
    path("notifications/<int:pk>/read/", views_admin.NotificationReadView.as_view(), name="notification-read"),
]
