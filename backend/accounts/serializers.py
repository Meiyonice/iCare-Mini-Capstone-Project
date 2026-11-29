from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from accounts.models import Role, User
from accounts.services import sync_student_access
from accounts.tickets import TicketError, read_registration_ticket
from sis.providers import SimulatedSISProvider


class MeSerializer(serializers.ModelSerializer):
    """What the signed-in account may know about itself."""

    role_label = serializers.CharField(source="get_role_display", read_only=True)
    access_state = serializers.CharField(read_only=True)
    student = serializers.SerializerMethodField()
    unread_notifications = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id", "username", "email", "role", "role_label", "full_name",
            "access_state", "access_expires_at", "student",
            "unread_notifications", "must_change_password",
        )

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


class SISVerifySerializer(serializers.Serializer):
    student_id = serializers.CharField(max_length=32)
    sis_password = serializers.CharField(write_only=True, trim_whitespace=False)


class RegisterSerializer(serializers.Serializer):
    """Redeems a registration ticket and creates the iCare account."""

    ticket = serializers.CharField()
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_username(self, value):
        value = value.strip()
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("That username is already taken.")
        return value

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

        # Password rules run against the chosen username so "ana123" / "ana1234"
        # is rejected.
        validate_password(attrs["password"], user=User(username=attrs["username"]))

        attrs["record"] = record
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        record = validated_data["record"]
        user = User.objects.create_user(
            username=validated_data["username"],
            email=validated_data.get("email", ""),
            password=validated_data["password"],
            role=Role.STUDENT,
            full_name=record.full_name,
            student_record=record,
        )
        # Burn the ticket so it cannot be replayed.
        record.registration_nonce = ""
        record.save(update_fields=["registration_nonce", "updated_at"])
        return sync_student_access(user)


class LoginSerializer(TokenObtainPairSerializer):
    """iCare credentials only — the SIS is never consulted after registration."""

    default_error_messages = {
        "no_active_account": "That username and password do not match an iCare account."
    }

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
                "is a mistake, contact the Guidance Office."
            )
            raise AuthenticationFailed(message, code="access_expired")

        data["user"] = MeSerializer(user).data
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
        user.save(update_fields=["password", "must_change_password", "updated_at"])
        return user
