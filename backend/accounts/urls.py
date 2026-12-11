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
    # Staff and administrator recovery: Account ID + a link to the registered,
    # verified email. Students keep the SIS-verified flow above.
    path("recovery/request/", views.email_recovery_request, name="recovery-request"),
    path("recovery/check/", views.email_recovery_check, name="recovery-check"),
    path("recovery/confirm/", views.email_recovery_confirm, name="recovery-confirm"),
    path("email/change/", views.email_change, name="email-change"),
    path("email/verify/", views.email_verify, name="email-verify"),
    # Staff invitations: the link works without a session, and the account is
    # activated only when a password is submitted.
    path("invitation/", views.staff_invitation, name="staff-invitation"),
    path(
        "invitation/accept/",
        views.staff_invitation_accept,
        name="staff-invitation-accept",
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
