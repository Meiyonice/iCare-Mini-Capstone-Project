from django.core.exceptions import ObjectDoesNotExist
from django.conf import settings
from django.http import Http404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.avatars import AvatarError, delete_avatar_file, process_avatar
from accounts import demo
from accounts.models import Notification, ProfileChangeRequest, User
from accounts.password_policy import policy_payload
from accounts.serializers import (
    OFFICIAL_PROFILE_FIELDS,
    ChangePasswordSerializer,
    LoginSerializer,
    MeSerializer,
    ProfileChangeRequestCreateSerializer,
    ProfileChangeRequestSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    SISVerifySerializer,
    StudentPasswordResetConfirmSerializer,
)
from accounts.services import compute_access_expires_at, revoke_sessions
from accounts.throttles import AuthRateThrottle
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
                    "here. Contact the Guidance Office."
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
            "your Student ID. If this was not you, contact the Guidance Office "
            "immediately."
        ),
    )
    record("auth.password_reset_self", actor=user, target=user, request=request)

    return Response({"detail": "Password reset. Sign in with your new password."})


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
    "student_record", "deleted_at",
}


@api_view(["GET", "PATCH", "DELETE"])
def me(request):
    """Read or update the signed-in account, or remove its profile picture."""
    if request.method == "PATCH":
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
    return Response({"detail": "Password updated."})
