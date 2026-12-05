from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from accounts.models import Notification, Role, SystemSettings, User
from accounts.services import next_account_id


class ManagedUserSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    access_state = serializers.CharField(read_only=True)
    student_id = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    is_deleted = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = (
            "id", "username", "full_name", "role", "role_label", "is_active",
            "department", "position", "access_state", "access_expires_at",
            "student_id", "date_joined", "last_login", "avatar_url", "is_deleted",
            "deleted_at", "deletion_reason", "must_change_password",
            "safeguarding_approver", "is_available", "contact_email",
            "contact_number",
        )

    def get_student_id(self, obj):
        return obj.student_record.student_id if obj.student_record else None

    def get_avatar_url(self, obj):
        if not obj.avatar:
            return None
        request = self.context.get("request")
        url = obj.avatar.url
        return request.build_absolute_uri(url) if request else url


class ManagedUserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    # Optional: leaving it blank makes the server issue the next Account ID.
    username = serializers.CharField(max_length=150, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = (
            "username", "full_name", "role", "department", "position", "password",
            "safeguarding_approver", "is_available", "contact_email",
            "contact_number",
        )

    def validate_username(self, value):
        value = (value or "").strip()
        if value and User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("That Account ID is already in use.")
        return value

    def validate_role(self, value):
        if value == Role.STUDENT:
            raise serializers.ValidationError(
                "Student accounts are created through SIS verification, not here."
            )
        return value

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate(self, attrs):
        if attrs.get("safeguarding_approver") and attrs.get("role", Role.PERSONNEL) not in {
            Role.ADMIN,
            Role.COORDINATOR,
        }:
            raise serializers.ValidationError(
                {"safeguarding_approver": "Only administrators and coordinators can be approvers."}
            )
        if not attrs.get("username"):
            attrs["username"] = next_account_id(attrs.get("role", Role.PERSONNEL))
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.must_change_password = True
        if user.role == Role.ADMIN:
            user.is_staff = True
        user.save()
        return user


class ManagedUserUpdateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)

    class Meta:
        model = User
        fields = (
            "full_name", "role", "is_active", "department", "position", "password",
            "safeguarding_approver", "is_available", "contact_email",
            "contact_number",
        )

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate_role(self, value):
        if value == Role.STUDENT:
            raise serializers.ValidationError(
                "Student accounts cannot be converted from this screen."
            )
        return value

    def validate(self, attrs):
        role = attrs.get("role", self.instance.role if self.instance else Role.PERSONNEL)
        approver = attrs.get(
            "safeguarding_approver",
            self.instance.safeguarding_approver if self.instance else False,
        )
        if approver and role not in {Role.ADMIN, Role.COORDINATOR}:
            raise serializers.ValidationError(
                {"safeguarding_approver": "Only administrators and coordinators can be approvers."}
            )
        return attrs

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
            instance.must_change_password = True
        # Role and Django-admin rights must never drift apart: a demoted
        # administrator keeps no /admin/ access.
        if instance.role == Role.ADMIN:
            instance.is_staff = True
        else:
            instance.is_staff = False
            instance.is_superuser = False
        instance.save()
        return instance


class StudentAccessSerializer(serializers.ModelSerializer):
    """A student account plus its enrollment and access state."""

    student_id = serializers.SerializerMethodField()
    program = serializers.SerializerMethodField()
    year_level = serializers.SerializerMethodField()
    enrollment_status = serializers.SerializerMethodField()
    enrollment_status_label = serializers.SerializerMethodField()
    status_effective_date = serializers.SerializerMethodField()
    access_state = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = (
            "id", "username", "full_name", "is_active", "student_id",
            "program", "year_level", "enrollment_status", "enrollment_status_label",
            "status_effective_date", "access_state", "access_expires_at",
            "access_disabled_at", "date_joined",
        )

    def _record(self, obj):
        return obj.student_record

    def get_student_id(self, obj):
        record = self._record(obj)
        return record.student_id if record else None

    def get_program(self, obj):
        record = self._record(obj)
        return record.program if record else ""

    def get_year_level(self, obj):
        record = self._record(obj)
        return record.year_level if record else ""

    def get_enrollment_status(self, obj):
        record = self._record(obj)
        return record.enrollment_status if record else None

    def get_enrollment_status_label(self, obj):
        record = self._record(obj)
        return record.get_enrollment_status_display() if record else ""

    def get_status_effective_date(self, obj):
        record = self._record(obj)
        return record.status_effective_date if record else None


class SystemSettingsSerializer(serializers.ModelSerializer):
    notify_days_before = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=365),
        allow_empty=False,
        max_length=5,
    )

    class Meta:
        model = SystemSettings
        fields = (
            "grace_days_graduated", "grace_days_dropped", "grace_days_expelled",
            "grace_days_other_termination", "notify_days_before",
            "acknowledge_within_hours", "followup_within_hours",
            "disclosure_access_hours", "recommendation_count",
            "recommendation_weights", "updated_at",
        )
        read_only_fields = ("updated_at",)

    def validate_notify_days_before(self, value):
        return sorted(set(value), reverse=True)

    def validate_recommendation_weights(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Provide an object of four weights.")
        allowed = {"expertise", "workload", "department", "availability"}
        unknown = set(value) - allowed
        if unknown:
            raise serializers.ValidationError(
                f"Unknown weight(s): {', '.join(sorted(unknown))}."
            )
        cleaned = {}
        for key in allowed:
            try:
                number = int(value.get(key, 0))
            except (TypeError, ValueError):
                raise serializers.ValidationError(f"{key} must be a whole number.")
            if number < 0 or number > 100:
                raise serializers.ValidationError(f"{key} must be between 0 and 100.")
            cleaned[key] = number
        if sum(cleaned.values()) <= 0:
            raise serializers.ValidationError("At least one weight must be above zero.")
        return cleaned


class NotificationSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    report_number = serializers.SerializerMethodField()
    is_read = serializers.BooleanField(read_only=True)
    # Not every notification still points at something the reader may open: a
    # report can be reassigned, released or closed before the bell is read. The
    # list uses this so an informational notice never becomes a dead link.
    can_open = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = (
            "id", "kind", "kind_label", "title", "body", "report", "report_number",
            "announcement_id", "created_at", "read_at", "is_read", "can_open",
        )

    def get_report_number(self, obj):
        return obj.report.report_number if obj.report else None

    def get_can_open(self, obj):
        if obj.report is None:
            return bool(obj.announcement_id)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        from reports.permissions import can_view_report

        return can_view_report(user, obj.report)
