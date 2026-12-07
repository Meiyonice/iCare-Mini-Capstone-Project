from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("sis/verify/", views.sis_verify, name="sis-verify"),
    path("register/", views.register, name="register"),
    path("password/reset/", views.student_password_reset, name="password-reset"),
    path(
        "password/reset/confirm/",
        views.student_password_reset_confirm,
        name="password-reset-confirm",
    ),
    path("login/", views.LoginView.as_view(), name="login"),
    path("password-policy/", views.password_policy, name="password-policy"),
    path("demo-accounts/", views.demo_accounts, name="demo-accounts"),
    path("refresh/", views.RefreshView.as_view(), name="token-refresh"),
    path("logout/", views.logout, name="logout"),
    path("me/", views.me, name="me"),
    path("avatar/", views.upload_avatar, name="avatar"),
    path("change-password/", views.change_password, name="change-password"),
    path("change-requests/", views.profile_change_requests, name="change-requests"),
]
