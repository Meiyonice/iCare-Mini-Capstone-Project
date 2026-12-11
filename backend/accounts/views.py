from django.core.exceptions import ObjectDoesNotExist
from django.conf import settings
from django.http import Http404
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.avatars import AvatarError, delete_avatar_file, process_avatar
from accounts import demo
from accounts.invitations import (
    MESSAGE_INVALID,
    MESSAGE_MISSING,
    InvitationActivateSerializer,
    InvitationError,
    accept_invitation,
    describe,
    find_invitation,
    invitation_message,
)
from accounts.models import Notification, ProfileChangeRequest, User
from accounts.password_policy import policy_payload
from accounts.recovery import (
    RECOVERY_RESPONSE,
    EmailVerificationError,
    clear_pending_email,
    confirm_email,
    issue_recovery_token,
    recovery_eligible,
    recovery_token_state,
    send_email_change_notice,
    send_email_changed_notice,
    send_password_changed_notice,
    send_recovery_email,
    send_verification_email,
    start_email_change,
)
from accounts.serializers import (
    OFFICIAL_PROFILE_FIELDS,
    ChangePasswordSerializer,
    EmailChangeSerializer,
    EmailVerifySerializer,
    LoginSerializer,
    MeSerializer,
    ProfileChangeRequestCreateSerializer,
    ProfileChangeRequestSerializer,
    ProfileUpdateSerializer,
    RecoveryConfirmSerializer,
    RecoveryRequestSerializer,
    RegisterSerializer,
    SISVerifySerializer,
    StudentPasswordResetConfirmSerializer,
)
from accounts.services import (
    compute_access_expires_at,
    revoke_sessions,
    session_fingerprint,
)
from accounts.throttles import (
    AuthRateThrottle,
    EmailVerificationThrottle,
    InvitationAcceptThrottle,
    InvitationCheckThrottle,
    RecoveryAccountThrottle,
    RecoveryCheckThrottle,
    RecoveryConfirmThrottle,
    RecoveryIpThrottle,
)
from accounts.tickets import issue_password_reset_ticket, issue_registration_ticket
from audit.services import record
from sis.providers import InvalidSISCredentials, get_sis_provider


def verify_with_sis(request, student_id, sis_password, failure_action):
    """Check a Student ID and school password against the SIS.

    Registration and password recovery ask the school the same question, so a
    bad credential gets the same body and the same audit entry from both.
    Returns ``(student, error_response)``; exactly one of the two is set.
    """
    try:
        return get_sis_provider().authenticate(student_id, sis_password), None
    except InvalidSISCredentials as exc:
        record(failure_action, request=request, student_id=student_id[:32])
        return None, Response(
            {"detail": str(exc), "code": "invalid_credentials"},
            status=status.HTTP_400_BAD_REQUEST,
        )


class RefreshView(TokenRefreshView):
    """Token refresh that answers 401 instead of 500 for a dead account.

    A refresh token can outlive its user (the account was deleted, or the
    development database was reset). SimpleJWT looks the user up and raises
    ``User.DoesNotExist``, which surfaced as a 500 and left clients retrying a
    request that can never succeed. The client needs a clean 401 so it can
    drop the stored session and show the login screen.
    """

    def post(self, request, *args, **kwargs):
        try:
            return super().post(request, *args, **kwargs)
        except ObjectDoesNotExist:
            return Response(
                {
                    "detail": "This session is no longer valid. Please log in again.",
                    "code": "user_not_found",
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthRateThrottle])
def sis_verify(request):
    """
    Stage 1 — check Student ID + SIS password against the simulated SIS.

    Returns a 15-minute single-use registration ticket. No session, no token.
    """
    serializer = SISVerifySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    student, error = verify_with_sis(
        request,
        serializer.validated_data["student_id"],
        serializer.validated_data["sis_password"],
        "auth.sis_verify_failed",
    )
    if error:
        return error

    provider = get_sis_provider()
    if not provider.enrollment_allows_registration(student):
        return Response(
            {
                "detail": (
                    f"Your enrollment status is '{student.get_enrollment_status_display()}'. "
                    "Only students who are currently enrolled can create an iCare account."
                ),
                "code": "not_enrolled",
                "enrollment_status": student.enrollment_status,
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    if student.is_linked:
        return Response(
            {
                "detail": (
                    "This Student ID already has an iCare account. "
                    "Log in with your iCare Account ID instead."
                ),
                "code": "already_registered",
            },
            status=status.HTTP_409_CONFLICT,
        )

    ticket, nonce, expires_in = issue_registration_ticket(student)
    student.registration_nonce = nonce
    student.save(update_fields=["registration_nonce", "updated_at"])

    record("auth.sis_verified", request=request, target=student, student_id=student.student_id)

    return Response(
        {
            "ticket": ticket,
            "expires_in": expires_in,
            "student": {
                "student_id": student.student_id,
                "full_name": student.full_name,
                "program": student.program,
                "year_level": student.year_level,
                "enrollment_status": student.enrollment_status,
            },
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthRateThrottle])
def register(request):
    """Stage 2 — redeem the ticket and create the iCare account (tokens included)."""
    serializer = RegisterSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()

    refresh = RefreshToken.for_user(user)
    refresh["pwd"] = session_fingerprint(user)
    record(
        "auth.registered",
        actor=user,
        target=user,
        request=request,
        student_id=user.student_record.student_id if user.student_record else "",
    )

    return Response(
        {
            "user": MeSerializer(user, context={"request": request}).data,
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthRateThrottle])
def student_password_reset(request):
    """Forgotten password, step 1: re-verify the student with the SIS.

    The school password is the only credential iCare can check without sending
    mail, so recovery goes through the same verification as registration: a
    15-minute single-use ticket, no session, no token.
    """
    serializer = SISVerifySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    student_id = serializer.validated_data["student_id"].strip()

    student, error = verify_with_sis(
        request,
        student_id,
        serializer.validated_data["sis_password"],
        "auth.password_reset_failed",
    )
    if error:
        return error

    account = student.linked_account
    if account is None:
        return Response(
            {
                "detail": (
                    "This Student ID does not have an iCare account yet. "
                    "Create one from the registration screen."
                ),
                "code": "no_account",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    if account.deleted_at is not None or not account.has_active_access():
        # An ended access period is not something a password reset can undo.
        return Response(
            {
                "detail": (
                    "Your iCare access has ended, so the password cannot be reset "
                    "here. Contact an iCare administrator."
                ),
                "code": "access_ended",
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    ticket, nonce, expires_in = issue_password_reset_ticket(student)
    student.recovery_nonce = nonce
    student.save(update_fields=["recovery_nonce", "updated_at"])

    record(
        "auth.password_reset_verified",
        request=request,
        target=student,
        student_id=student.student_id,
    )

    return Response(
        {
            "ticket": ticket,
            "expires_in": expires_in,
            # Answering with the Account ID doubles as "forgot username": the
            # caller has just proved they are that student.
            "account_id": account.username,
            "full_name": student.full_name,
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthRateThrottle])
def student_password_reset_confirm(request):
    """Forgotten password, step 2: redeem the ticket and set a new password."""
    serializer = StudentPasswordResetConfirmSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()

    # Anyone holding a session on another device is signed out.
    revoke_sessions(user)
    Notification.objects.create(
        user=user,
        kind=Notification.Kind.SECURITY_ALERT,
        title="Your iCare password was reset",
        body=(
            "Your password was changed from the sign-in screen after verifying "
            "your Student ID. If this was not you, contact an iCare administrator "
            "immediately."
        ),
    )
    record("auth.password_reset_self", actor=user, target=user, request=request)

    return Response({"detail": "Password reset. Sign in with your new password."})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RecoveryAccountThrottle, RecoveryIpThrottle])
def email_recovery_request(request):
    """
    Staff/administrator recovery, step 1: ask for the registered email link.

    Every request receives the same answer, whether the account exists, is a
    student, has no email or has never verified one. Only an account that passes
    every check is actually emailed.
    """
    serializer = RecoveryRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    account_id = serializer.validated_data["account_id"].strip()

    user = User.objects.filter(username__iexact=account_id).first()
    eligible = recovery_eligible(user)
    accepted = False
    if eligible:
        raw_token = issue_recovery_token(user, request)
        accepted = send_recovery_email(user, raw_token)

    # Tokens never enter the audit trail; only the outcome of the request does.
    # "accepted" means the mail provider took the message, not that it reached an
    # inbox. Historical entries may still use the older "delivered" key.
    record(
        "auth.recovery_requested",
        request=request,
        target=user if user is not None else None,
        matched=user is not None,
        eligible=eligible,
        accepted=accepted,
    )
    return Response({"detail": RECOVERY_RESPONSE})


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RecoveryCheckThrottle])
def email_recovery_check(request):
    """Say whether a reset link is still usable, without spending it.

    The reset page asks this on load, so an expired or already-used link is
    reported before the reader types a password. The answer says nothing about
    any account: an unknown token and an expired one look the same.
    """
    token = recovery_token_state(request.query_params.get("token", ""))
    if token is None:
        return Response({"valid": False})
    return Response({"valid": True, "expires_at": token.expires_at})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RecoveryConfirmThrottle, AuthRateThrottle])
def email_recovery_confirm(request):
    """Staff/administrator recovery, step 2: redeem the link and set a password."""
    serializer = RecoveryConfirmSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()

    revoke_sessions(user)
    Notification.objects.create(
        user=user,
        kind=Notification.Kind.SECURITY_ALERT,
        title="Your iCare password was reset",
        body=(
            "Your password was changed from the password recovery page after "
            "confirming your registered email address. If this was not you, reset "
            "your password again immediately and contact the school administrator."
        ),
    )
    record("auth.password_reset_email", actor=user, target=user, request=request)
    send_password_changed_notice(user, sessions_revoked=True, source="recovery")

    return Response({"detail": "Password reset. Sign in with your new password."})


@api_view(["POST"])
@throttle_classes([EmailVerificationThrottle])
def email_change(request):
    """Start verifying a new recovery email. The old verified one stays active."""
    serializer = EmailChangeSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    email = serializer.validated_data["email"]
    previous_email = request.user.contact_email if request.user.has_verified_email else ""

    try:
        raw_token = start_email_change(request.user, email, request)
    except EmailVerificationError as exc:
        return Response({"email": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)

    accepted = send_verification_email(request.user, raw_token)
    record(
        "account.email_change_requested",
        actor=request.user,
        target=request.user,
        request=request,
        accepted=accepted,
    )
    if not accepted:
        # A pending address that never reached an inbox would leave the Account
        # page saying a message is on its way. Forget it so the screen matches
        # reality; the person can enter the address again and retry.
        clear_pending_email(request.user)
        return Response(
            {
                "detail": (
                    "The verification email could not be sent. Check the mail "
                    "settings and try again."
                )
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )

    send_email_change_notice(previous_email)
    return Response(MeSerializer(request.user, context={"request": request}).data)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([EmailVerificationThrottle])
def email_verify(request):
    """Confirm a pending recovery email; the link works without a session."""
    serializer = EmailVerifySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        user, previous_email = confirm_email(serializer.validated_data["token"])
    except EmailVerificationError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    # The old address is told only after the change is committed. A delivery
    # failure there is logged and does not undo a successful verification.
    previous_notified = send_email_changed_notice(previous_email, user.contact_email)
    record(
        "account.email_verified",
        actor=user,
        target=user,
        request=request,
        previous_address_notified=previous_notified,
    )
    return Response(
        {"detail": "Email verified. It can now be used for password recovery."}
    )


class LoginView(TokenObtainPairView):
    """iCare Account ID + password. Rejects accounts past their grace period."""

    serializer_class = LoginSerializer
    throttle_classes = [AuthRateThrottle]

    def post(self, request, *args, **kwargs):
        username = (request.data.get("username") or "").strip()
        try:
            response = super().post(request, *args, **kwargs)
        except AuthenticationFailed:
            record("auth.login_failed", request=request, username=username[:150])
            raise
        user = User.objects.filter(username__iexact=username).first() if username else None
        record("auth.login", actor=user, request=request)
        return response


@api_view(["GET"])
@permission_classes([AllowAny])
def password_policy(request):
    """The password rules, so both clients can show and enforce the same list."""
    return Response(policy_payload())


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([AuthRateThrottle])
def demo_accounts(request):
    """Demonstration credentials for the sign-in screens.

    Deliberately absent unless the backend runs in demo mode: with DEBUG off it
    answers 404, so a deployment never publishes accounts that exist for a
    presentation.
    """
    if not getattr(settings, "DEMO_ACCOUNTS", False):
        raise Http404
    return Response(demo.payload())


# Never writable through the account endpoint, whatever the frontend sends.
PROTECTED_PROFILE_FIELDS = {
    "username", "role", "is_active", "is_staff", "is_superuser",
    "student_record", "deleted_at", "contact_email_verified_at",
    "pending_email", "pending_email_token_hash", "pending_email_expires_at",
}


@api_view(["GET", "PATCH", "DELETE"])
def me(request):
    """Read or update the signed-in account, or remove its profile picture."""
    if request.method == "PATCH":
        if "contact_email" in request.data:
            return Response(
                {
                    "detail": (
                        "A new email address must be verified before it can be used. "
                        "Send a verification link from Account Settings."
                    ),
                    "fields": ["contact_email"],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        protected = PROTECTED_PROFILE_FIELDS.intersection(request.data)
        if protected:
            return Response(
                {
                    "detail": (
                        "This field is managed by the school and cannot be changed "
                        "from your account."
                    ),
                    "fields": sorted(protected),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        official = set(OFFICIAL_PROFILE_FIELDS).intersection(request.data)
        if official:
            return Response(
                {
                    "detail": (
                        "Full name, department and position are official records. "
                        "Submit a change request and an administrator will review it."
                    ),
                    "fields": sorted(official),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record("user.profile_updated", actor=request.user, target=request.user,
               request=request, fields=sorted(request.data.keys()))
    if request.method == "DELETE":
        delete_avatar_file(request.user)
        record("user.avatar_removed", actor=request.user, target=request.user, request=request)

    return Response(
        MeSerializer(request.user, context={"request": request}).data
    )


@api_view(["GET", "POST"])
def profile_change_requests(request):
    """List the signed-in user's official-information requests, or submit one."""
    if request.method == "GET":
        queryset = request.user.profile_change_requests.select_related("decided_by")[:50]
        return Response(ProfileChangeRequestSerializer(queryset, many=True).data)

    serializer = ProfileChangeRequestCreateSerializer(
        data=request.data, context={"request": request}
    )
    serializer.is_valid(raise_exception=True)
    change = ProfileChangeRequest.objects.create(
        user=request.user, **serializer.validated_data
    )
    record(
        "account.change_requested",
        actor=request.user,
        target=request.user,
        request=request,
        field=change.field,
        requested_value=change.requested_value,
    )
    return Response(
        ProfileChangeRequestSerializer(change).data, status=status.HTTP_201_CREATED
    )


@api_view(["POST", "DELETE"])
def upload_avatar(request):
    """Crop, resize and store a profile picture; delete the previous file."""
    if request.method == "DELETE":
        delete_avatar_file(request.user)
        record("user.avatar_removed", actor=request.user, target=request.user, request=request)
        return Response(
            MeSerializer(request.user, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )

    if "avatar" not in request.FILES:
        return Response(
            {"avatar": ["Choose an image to upload."]},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        processed = process_avatar(request.FILES["avatar"], request.user)
    except AvatarError as exc:
        return Response({"avatar": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)

    old_name = request.user.avatar.name if request.user.avatar else None
    old_storage = request.user.avatar.storage if request.user.avatar else None

    request.user.avatar.save(processed.name, processed, save=False)
    request.user.save(update_fields=["avatar", "updated_at"])

    if old_name and old_storage:
        try:
            if old_name != request.user.avatar.name:
                old_storage.delete(old_name)
        except Exception:
            pass

    record("user.avatar_updated", actor=request.user, target=request.user, request=request)
    return Response(
        MeSerializer(request.user, context={"request": request}).data,
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
def logout(request):
    """Blacklists the supplied refresh token."""
    token = request.data.get("refresh")
    if not token:
        return Response(
            {"detail": "A refresh token is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        RefreshToken(token).blacklist()
    except TokenError:
        return Response(
            {"detail": "That refresh token is invalid or already expired."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    record("auth.logout", actor=request.user, request=request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
def change_password(request):
    serializer = ChangePasswordSerializer(
        data=request.data, context={"request": request}
    )
    serializer.is_valid(raise_exception=True)
    serializer.save()
    record("auth.password_changed", actor=request.user, request=request)
    # A password change ends other sessions, not just this tab. The frontend
    # signs the current session out as well.
    revoke_sessions(request.user)
    # A verified address gets a security notice even when recovery mail is not
    # involved. Delivery failure never undoes the password change.
    send_password_changed_notice(request.user, sessions_revoked=True, source="settings")
    return Response({"detail": "Password updated."})


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([InvitationCheckThrottle])
def staff_invitation(request):
    """Read the invitation behind a link. No session, and nothing is activated.

    Reports why a link cannot be used (expired, used, cancelled) before the
    invitee types a password.
    """
    token = (request.query_params.get("token") or "").strip()
    if not token:
        return Response(
            {"valid": False, "message": MESSAGE_MISSING},
            status=status.HTTP_400_BAD_REQUEST,
        )
    invitation = find_invitation(token)
    if invitation is None:
        return Response(
            {"valid": False, "message": MESSAGE_INVALID},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not invitation.is_usable:
        return Response(
            {"valid": False, "message": invitation_message(invitation)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response({"valid": True, **describe(invitation)})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([InvitationAcceptThrottle])
def staff_invitation_accept(request):
    """Set the invited person's password and activate the account."""
    serializer = InvitationActivateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    token = serializer.validated_data["token"].strip()
    password = serializer.validated_data["new_password"]
    try:
        user = accept_invitation(token, password)
    except InvitationError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    record("user.activated", actor=user, target=user, request=request)
    return Response(
        {
            "detail": (
                "Your iCare account is ready. Sign in with your Account ID and the "
                "password you just chose."
            ),
            "account_id": user.username,
        }
    )
