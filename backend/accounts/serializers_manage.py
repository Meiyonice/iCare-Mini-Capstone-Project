from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from accounts.models import Notification, Role, SystemSettings, User


class ManagedUserSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    access_state = serializers.CharField(read_only=True)
    student_id = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id", "username", "email", "full_name", "role", "role_label", "is_active",
            "department", "position", "access_state", "access_expires_at",
            "student_id", "date_joined", "last_login",
        )

    def get_student_id(self, obj):
        return obj.student_record.student_id if obj.student_record else None


class ManagedUserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    class Meta:
        model = User
        fields = ("username", "email", "full_name", "role", "department", "position", "password")

    def validate_role(self, value):
        if value == Role.STUDENT:
            raise serializers.ValidationError(
                "Student accounts are created through SIS verification, not here."
            )
        return value

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        if user.role == Role.ADMIN:
            user.is_staff = True
        user.save()
        return user


class ManagedUserUpdateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)

    class Meta:
        model = User
        fields = ("full_name", "email", "role", "is_active", "department", "position", "password")

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate_role(self, value):
        if value == Role.STUDENT:
            raise serializers.ValidationError(
                "Student accounts cannot be converted from this screen."
            )
        return value

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        if instance.role == Role.ADMIN:
            instance.is_staff = True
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
            "id", "username", "full_name", "email", "is_active", "student_id",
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
            "grace_days_other_termination", "notify_days_before", "updated_at",
        )
        read_only_fields = ("updated_at",)

    def validate_notify_days_before(self, value):
        return sorted(set(value), reverse=True)


class NotificationSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    report_number = serializers.SerializerMethodField()
    is_read = serializers.BooleanField(read_only=True)

    class Meta:
        model = Notification
        fields = (
            "id", "kind", "kind_label", "title", "body", "report", "report_number",
            "created_at", "read_at", "is_read",
        )

    def get_report_number(self, obj):
        return obj.report.report_number if obj.report else None
