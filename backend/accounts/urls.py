from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("sis/verify/", views.sis_verify, name="sis-verify"),
    path("register/", views.register, name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("refresh/", views.RefreshView.as_view(), name="token-refresh"),
    path("logout/", views.logout, name="logout"),
    path("me/", views.me, name="me"),
    path("change-password/", views.change_password, name="change-password"),
]
