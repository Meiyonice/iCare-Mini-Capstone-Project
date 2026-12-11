from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from accounts.departments import DEPARTMENT_CODES
from accounts.models import Notification, Role, SystemSettings, User
from accounts.password_policy import stamp
from accounts.services import next_account_id


class ManagedUserSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    access_state = serializers.CharField(read_only=True)
    student_id = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    is_deleted = serializers.BooleanField(read_only=True)
    department_name = serializers.CharField(source="department_label", read_only=True)

    class Meta:
        model = User
        fields = (
            "id", "username", "full_name", "role", "role_label", "is_active",
            "department", "department_name", "position", "access_state",
            "access_expires_at", "student_id", "date_joined", "last_login",
            "avatar_url", "is_deleted", "deleted_at", "deletion_reason",
            "must_change_password", "contact_email", "contact_email_verified_at",
            "pending_email", "contact_number",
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
    # The model carries the office choices, but an administrator may hold a
    # plain unit name, so the picked value is checked in validate_department.
    department = serializers.CharField(
        max_length=24, required=False, allow_blank=True
    )

    class Meta:
        model = User
        fields = (
            "username", "full_name", "role", "department", "position", "password",
            "contact_email", "contact_number",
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

    def validate_contact_email(self, value):
        return (value or "").strip().lower()

    def validate_department(self, value):
        # Administrators are not tied to a routed office, so they may carry a
        # plain unit name such as BSIT; personnel must belong to a real office.
        role = self.initial_data.get("role")
        if value and value not in DEPARTMENT_CODES and role != Role.ADMIN:
            raise serializers.ValidationError("Choose one of the school's offices.")
        return value

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate(self, attrs):
        # The API is for staff accounts only, so an omitted role means personnel.
        # Without setting it here the model's default (student) would slip in.
        attrs.setdefault("role", Role.PERSONNEL)
        # A personnel account works a department's caseload, so it needs an
        # office; without one it could see nothing.
        if attrs.get("role") == Role.PERSONNEL and not attrs.get("department"):
            raise serializers.ValidationError(
                {"department": "Choose the office this person works in."}
            )
        if not attrs.get("username"):
            attrs["username"] = next_account_id(attrs["role"])
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.must_change_password = True
        stamp(user)
        if user.role == Role.ADMIN:
            user.is_staff = True
        user.save()
        return user


class ManagedUserUpdateSerializer(serializers.ModelSerializer):
    # Password is deliberately absent: an administrator can manage the account,
    # but cannot choose, view or set another person's password. Recovery goes
    # through the account holder's verified email instead.
    department = serializers.CharField(
        max_length=24, required=False, allow_blank=True
    )

    class Meta:
        model = User
        fields = (
            "full_name", "role", "is_active", "department", "position",
            "contact_email", "contact_number",
        )

    def validate_role(self, value):
        if value == Role.STUDENT:
            raise serializers.ValidationError(
                "Student accounts cannot be converted from this screen."
            )
        return value

    def validate_department(self, value):
        role = self.initial_data.get("role") or getattr(self.instance, "role", None)
        if value and value not in DEPARTMENT_CODES and role != Role.ADMIN:
            raise serializers.ValidationError("Choose one of the school's offices.")
        return value

    def validate_contact_email(self, value):
        return (value or "").strip().lower()

    def validate(self, attrs):
        role = attrs.get("role", self.instance.role if self.instance else Role.PERSONNEL)
        department = attrs.get(
            "department", self.instance.department if self.instance else ""
        )
        if role == Role.PERSONNEL and not department:
            raise serializers.ValidationError(
                {"department": "Choose the office this person works in."}
            )
        return attrs

    def update(self, instance, validated_data):
        previous_email = (instance.contact_email or "").strip().lower()
        for field, value in validated_data.items():
            setattr(instance, field, value)

        # An address typed by an administrator is not proof that the account
        # holder can read it, so any changed contact email starts unverified.
        # Password recovery keeps ignoring it until the owner confirms it.
        if "contact_email" in validated_data:
            new_email = (instance.contact_email or "").strip().lower()
            instance.contact_email = new_email
            if new_email != previous_email or not new_email:
                instance.contact_email_verified_at = None
                instance.pending_email = ""
                instance.pending_email_token_hash = ""
                instance.pending_email_expires_at = None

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
            "acknowledge_within_hours", "followup_within_hours", "updated_at",
        )
        read_only_fields = ("updated_at",)

    def validate_notify_days_before(self, value):
        return sorted(set(value), reverse=True)


class NotificationSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    report_number = serializers.SerializerMethodField()
    is_read = serializers.BooleanField(read_only=True)
    target = serializers.SerializerMethodField()
    # Not every notification still points at something the reader may open: a
    # report can be closed or routed away before the bell is read. The list
    # uses this so an informational notice never becomes a dead link.
    can_open = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = (
            "id", "kind", "kind_label", "title", "body", "report", "report_number",
            "announcement_id", "target", "created_at", "read_at", "is_read", "can_open",
        )

    def get_report_number(self, obj):
        return obj.report.report_number if obj.report else None

    def get_target(self, obj):
        """The exact page a notification opens, or an empty string.

        A message belongs in the conversation, a coordination invitation in the
        dashboard inbox where it can still be answered, and an announcement in
        its own page. Falling back to the report keeps older notices useful.
        """
        if obj.announcement_id:
            return f"/announcements/{obj.announcement_id}"
        if obj.report_id:
            if obj.kind == Notification.Kind.NEW_MESSAGE:
                return f"/messages?report={obj.report_id}"
            if obj.kind == Notification.Kind.COORDINATION_REQUESTED:
                return f"/dashboard?invite={obj.report_id}"
            # A follow-up report opens its own page, which links to the parent.
            return f"/reports/{obj.report_id}"
        # A report notice whose report was deleted has nowhere to go. Returning
        # an empty target says "no destination" instead of sending the reader
        # to the Account page, which looked like an unrelated tab opening.
        if obj.kind in {
            Notification.Kind.NEW_REPORT,
            Notification.Kind.REPORT_UPDATE,
            Notification.Kind.NEW_MESSAGE,
            Notification.Kind.COORDINATION_REQUESTED,
            Notification.Kind.COORDINATION_ACCEPTED,
            Notification.Kind.COORDINATION_DECLINED,
            Notification.Kind.REPORT_OVERDUE,
            Notification.Kind.CRITICAL_ESCALATION,
        }:
            return ""
        if obj.kind == Notification.Kind.SECURITY_ALERT:
            return "/account?section=security"
        if obj.kind == Notification.Kind.SYSTEM:
            return "/account?section=profile"
        return "/account"

    def get_can_open(self, obj):
        if obj.report is None:
            return bool(obj.announcement_id)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        from reports.permissions import can_view_report

        return can_view_report(user, obj.report)
