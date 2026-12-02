from django.urls import path

from announcements import views

app_name = "announcements"

urlpatterns = [
    path("", views.AnnouncementListCreateView.as_view(), name="list"),
    path("<int:pk>/", views.AnnouncementDetailView.as_view(), name="detail"),
    path("<int:pk>/publish/", views.AnnouncementPublishView.as_view(), name="publish"),
    path("<int:pk>/archive/", views.AnnouncementArchiveView.as_view(), name="archive"),
    path("<int:pk>/revoke/", views.AnnouncementRevokeView.as_view(), name="revoke"),
]
