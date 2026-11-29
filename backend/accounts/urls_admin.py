from django.urls import path

from accounts import views_admin

app_name = "accounts-manage"

urlpatterns = [
    path("manage/users/", views_admin.ManagedUserListView.as_view(), name="users"),
    path("manage/users/<int:pk>/", views_admin.ManagedUserDetailView.as_view(), name="user"),
    path("manage/students/", views_admin.StudentAccessListView.as_view(), name="students"),
    path("manage/personnel/", views_admin.PersonnelListView.as_view(), name="personnel"),
    path("manage/settings/", views_admin.SystemSettingsView.as_view(), name="settings"),
    path("notifications/", views_admin.NotificationListView.as_view(), name="notifications"),
    path("notifications/read-all/", views_admin.NotificationReadAllView.as_view(), name="notifications-read-all"),
    path("notifications/<int:pk>/read/", views_admin.NotificationReadView.as_view(), name="notification-read"),
]
