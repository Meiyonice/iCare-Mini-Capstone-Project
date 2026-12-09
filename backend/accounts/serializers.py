import re

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from accounts.password_policy import stamp
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from accounts.departments import DEPARTMENT_CODES
from accounts.models import PasswordRecoveryToken, ProfileChangeRequest, Role, User
from accounts.recovery import (
    RecoveryError,
    confirm_recovery,
    hash_token,
    invalidate_recovery_tokens,
    normalise_email,
    recovery_eligible,
)
from accounts.services import session_fingerprint, sync_student_access
from accounts.tickets import (
    TicketError,
    read_password_reset_ticket,
    read_registration_ticket,
)
from sis.providers import SimulatedSISProvider


class MeSerializer(serializers.ModelSerializer):
    """What the signed-in account may know about itself."""

    role_label = serializers.CharField(source="get_role_display", read_only=True)
    access_state = serializers.CharField(read_only=True)
    student = serializers.SerializerMethodField()
    unread_notifications = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    department_name = serializers.CharField(source="department_label", read_only=True)
    time_zone = serializers.SerializerMethodField()
    contact_email_verified = serializers.BooleanField(
        source="has_verified_email", read_only=True
    )

    class Meta:
        model = User
        fields = (
            "id", "username", "role", "role_label", "full_name",
            "access_state", "access_expires_at", "student", "department",
            "department_name", "position", "avatar_url", "must_change_password",
            "unread_notifications", "contact_email", "contact_email_verified",
            "pending_email", "contact_number", "theme_preference", "time_zone",
        )

    def get_time_zone(self, obj):
        return settings.TIME_ZONE

    def get_student(self, obj):
        record = obj.student_record
        if record is None:
            return None
        return {
            "student_id": record.student_id,
            "program": record.program,
            "year_level": record.year_level,
            "enrollment_status": record.enrollment_status,
        }

    def get_unread_notifications(self, obj):
        return obj.notifications.filter(read_at__isnull=True).count()

    def get_avatar_url(self, obj):
        if not obj.avatar:
            return None
        request = self.context.get("request")
        url = obj.avatar.url
        return request.build_absolute_uri(url) if request else url


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """
    The fields the account holder may change immediately.

    Full name, department and position are deliberately absent: they are
    official records and go through ProfileChangeRequest so another
    administrator reviews them. Account ID, role and sign-in state are never
    writable here.
    """

    class Meta:
        model = User
        # Email is absent on purpose: a new address must be verified through
        # /api/auth/email/change/ before it can be used for recovery.
        fields = ("contact_number", "theme_preference")

    def validate_contact_number(self, value):
        value = (value or "").strip()
        if not value:
            return ""
        if not re.fullmatch(r"\+?[0-9][0-9 ()\-]{5,24}", value):
            raise serializers.ValidationError(
                "Enter a valid contact number, e.g. +63 917 123 4567."
            )
        return value


# Fields that require administrator approval before they take effect.
OFFICIAL_PROFILE_FIELDS = tuple(ProfileChangeRequest.Field.values)


class ProfileChangeRequestSerializer(serializers.ModelSerializer):
    field_label = serializers.CharField(source="get_field_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    decided_by_name = serializers.SerializerMethodField()
    user_name = serializers.SerializerMethodField()
    username = serializers.SerializerMethodField()
    user_role_label = serializers.SerializerMethodField()

    class Meta:
        model = ProfileChangeRequest
        fields = (
            "id", "user", "user_name", "username", "user_role_label", "field",
            "field_label", "current_value", "requested_value", "reason", "status",
            "status_label", "created_at", "decided_at", "decided_by_name",
            "decision_reason",
        )

    def get_decided_by_name(self, obj):
        return obj.decided_by.display_name if obj.decided_by else None

    def get_user_name(self, obj):
        return obj.user.display_name

    def get_username(self, obj):
        return obj.user.username

    def get_user_role_label(self, obj):
        return obj.user.get_role_display()


class ProfileChangeRequestCreateSerializer(serializers.Serializer):
    field = serializers.ChoiceField(choices=ProfileChangeRequest.Field.choices)
    requested_value = serializers.CharField(max_length=150)
    reason = serializers.CharField(max_length=500)

    def validate(self, attrs):
        user = self.context["request"].user
        field = attrs["field"]
        requested = attrs["requested_value"].strip()
        current = (getattr(user, field, "") or "").strip()

        if field == ProfileChangeRequest.Field.FULL_NAME and len(requested) < 2:
            raise serializers.ValidationError(
                {"requested_value": "Enter your full official name."}
            )
        if field == ProfileChangeRequest.Field.DEPARTMENT and requested not in DEPARTMENT_CODES:
            raise serializers.ValidationError(
                {"requested_value": "Choose one of the school's offices."}
            )
        if not requested:
            raise serializers.ValidationError(
                {"requested_value": "Enter the value you are asking for."}
            )
        if requested == current:
            raise serializers.ValidationError(
                {"requested_value": "That is already the value on your account."}
            )
        if ProfileChangeRequest.objects.filter(
            user=user, field=field, status=ProfileChangeRequest.Status.PENDING
        ).exists():
            raise serializers.ValidationError(
                {"field": "That change is already awaiting review."}
            )
        attrs["requested_value"] = requested
        attrs["current_value"] = current
        attrs["reason"] = attrs["reason"].strip()
        return attrs


class SISVerifySerializer(serializers.Serializer):
    student_id = serializers.CharField(max_length=32)
    sis_password = serializers.CharField(write_only=True, trim_whitespace=False)


class RegisterSerializer(serializers.Serializer):
    """Redeems a registration ticket and creates the iCare account.

    The Account ID is not chosen: it is the Student ID the SIS just verified.
    That gives the student one identifier they already carry, stops anyone from
    claiming a staff-style ID (``ADM-…``, ``STF-…``) or another student's ID, and
    means there is no forgotten username to recover.
    """

    ticket = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError(
                {"password_confirm": "The two passwords do not match."}
            )

        try:
            record = read_registration_ticket(attrs["ticket"])
        except TicketError as exc:
            raise serializers.ValidationError({"ticket": str(exc)}) from exc

        if record.is_linked:
            raise serializers.ValidationError(
                {"ticket": "This student ID already has an iCare account. Please log in."}
            )

        # Re-checked at redemption time: enrolment may have changed since the
        # ticket was issued.
        if not SimulatedSISProvider.enrollment_allows_registration(record):
            raise serializers.ValidationError(
                {"ticket": "This student is no longer eligible to create an iCare account."}
            )

        username = (record.student_id or "").strip()
        if not username:
            raise serializers.ValidationError(
                {"ticket": "That SIS record has no Student ID to use as an Account ID."}
            )
        if User.objects.filter(username__iexact=username).exists():
            # Only reachable if a staff account was created with a
            # student-looking ID by hand; never silently reuse the name.
            raise serializers.ValidationError(
                {
                    "ticket": (
                        "This Student ID cannot be issued as an Account ID because "
                        "another account already uses it. Contact an iCare administrator."
                    )
                }
            )

        # Password rules run against the Account ID so a password equal to the
        # Student ID is rejected.
        validate_password(attrs["password"], user=User(username=username))

        attrs["username"] = username
        attrs["record"] = record
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        record = validated_data["record"]
        user = User.objects.create_user(
            username=validated_data["username"],
            password=validated_data["password"],
            role=Role.STUDENT,
            full_name=record.full_name,
            student_record=record,
        )
        # The password just passed the current policy, so record that version.
        stamp(user)
        user.save(update_fields=["password_policy_version", "updated_at"])
        # Burn the ticket so it cannot be replayed.
        record.registration_nonce = ""
        record.save(update_fields=["registration_nonce", "updated_at"])
        return sync_student_access(user)


class LoginSerializer(TokenObtainPairSerializer):
    """iCare credentials only — the SIS is never consulted after registration."""

    default_error_messages = {
        "no_active_account": "That Account ID and password do not match an iCare account."
    }

    def get_token(self, user):
        token = super().get_token(user)
        # Read by accounts.authentication: a temporary password may only be
        # exchanged for access to the password-change endpoint.
        token["must_change_password"] = bool(user.must_change_password)
        # Read by accounts.authentication: a later password change invalidates
        # every access token issued under the old password.
        token["pwd"] = session_fingerprint(user)
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        user = self.user

        # Backend enforcement of the grace period: even with the correct
        # password, an expired student gets no token.
        if not user.has_active_access():
            message = "Your iCare access has ended"
            if user.access_expires_at:
                from django.utils import timezone

                ended = timezone.localtime(user.access_expires_at)
                message += f" (grace period finished {ended:%B %d, %Y})"
            message += (
                ". Your account and report history are kept. If you believe this "
                "is a mistake, contact an iCare administrator."
            )
            raise AuthenticationFailed(message, code="access_expired")

        # The request context is required so avatar URLs come back absolute;
        # without it the browser resolves them against the Vite origin and the
        # picture shows as a broken image.
        data["user"] = MeSerializer(user, context=self.context).data
        return data


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("That is not your current password.")
        return value

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError(
                {"new_password_confirm": "The two passwords do not match."}
            )
        validate_password(attrs["new_password"], user=self.context["request"].user)
        return attrs

    def save(self, **kwargs):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.must_change_password = False
        stamp(user)
        user.save(
            update_fields=[
                "password", "must_change_password", "password_policy_version", "updated_at",
            ]
        )
        # A reset link issued before this change must not keep working.
        invalidate_recovery_tokens(user)
        return user


class StudentPasswordResetConfirmSerializer(serializers.Serializer):
    """Step 2: redeem the reset ticket and set the new password."""

    ticket = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError(
                {"new_password_confirm": "The two passwords do not match."}
            )

        try:
            record = read_password_reset_ticket(attrs["ticket"])
        except TicketError as exc:
            raise serializers.ValidationError({"ticket": str(exc)}) from exc

        user = record.linked_account
        if user is None or user.deleted_at is not None:
            raise serializers.ValidationError(
                {"ticket": "That Student ID has no active iCare account."}
            )
        # Re-checked at redemption time: access may have ended since step 1.
        if not user.has_active_access():
            raise serializers.ValidationError(
                {
                    "ticket": (
                        "Your iCare access has ended, so this password cannot be "
                        "reset here. Contact an iCare administrator."
                    )
                }
            )

        validate_password(attrs["new_password"], user=user)
        attrs["user"] = user
        attrs["record"] = record
        return attrs

    def save(self, **kwargs):
        user = self.validated_data["user"]
        record = self.validated_data["record"]
        user.set_password(self.validated_data["new_password"])
        # The student chose this password themselves, so no forced change.
        user.must_change_password = False
        stamp(user)
        user.save(
            update_fields=[
                "password", "must_change_password", "password_policy_version", "updated_at",
            ]
        )
        record.recovery_nonce = ""
        record.save(update_fields=["recovery_nonce", "updated_at"])
        invalidate_recovery_tokens(user)
        return user


class RecoveryRequestSerializer(serializers.Serializer):
    """The only input the recovery request accepts: an Account ID."""

    account_id = serializers.CharField(max_length=150)


class RecoveryConfirmSerializer(serializers.Serializer):
    """Redeem an emailed recovery token and choose a new password."""

    token = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError(
                {"new_password_confirm": "The two passwords do not match."}
            )

        digest = hash_token(attrs["token"].strip())
        token = (
            PasswordRecoveryToken.objects.select_related("user")
            .filter(token_hash=digest, used_at__isnull=True)
            .first()
        )
        if token is None or token.expires_at <= timezone.now():
            raise serializers.ValidationError(
                {"token": "This reset link is invalid or has expired. Request a new one."}
            )
        if not recovery_eligible(token.user):
            raise serializers.ValidationError(
                {
                    "token": (
                        "This account cannot reset its password by email right now. "
                        "Contact the school administrator."
                    )
                }
            )

        validate_password(attrs["new_password"], user=token.user)
        attrs["user"] = token.user
        return attrs

    def save(self, **kwargs):
        try:
            return confirm_recovery(
                self.validated_data["token"], self.validated_data["new_password"]
            )
        except RecoveryError as exc:
            raise serializers.ValidationError({"token": str(exc)}) from exc


class EmailChangeSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def validate_email(self, value):
        return normalise_email(value)


class EmailVerifySerializer(serializers.Serializer):
    token = serializers.CharField(write_only=True)
