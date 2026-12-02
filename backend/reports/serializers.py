"""
Report serializers.

Two separate families, deliberately:

* ``Student*`` — the reporter's own view. Includes the tracking code, and the
  one-time secret code on the creation response.
* ``Staff*``   — personnel and administrators. **Never** includes the submitting
  user for an anonymous report; the only reporter information is the payload
  from ``permissions.reporter_payload``.

Keeping them apart (rather than one serializer with conditional fields) means a
mistake cannot quietly expose a field: the field simply does not exist.
"""

from rest_framework import serializers

from accounts.models import Role, STAFF_ROLES, User
from reports.models import (
    AttachmentKind,
    Category,
    Priority,
    Report,
    ReportAssignment,
    ReportAttachment,
    ReportMessage,
    ReportPriorityChange,
    ReportStatus,
    ReportStatusHistory,
    ReportType,
    SenderRole,
)
from reports.permissions import reporter_payload


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "slug", "icon", "order", "is_active", "default_department")


class CategoryWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("name", "icon", "order", "is_active", "default_department")

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A category name is required.")
        qs = Category.objects.filter(name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("That category already exists.")
        return value

    def validate_order(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Order must be zero or greater.")
        return value


class AttachmentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    original_name = serializers.SerializerMethodField()

    class Meta:
        model = ReportAttachment
        fields = ("id", "kind", "original_name", "mime_type", "size_bytes", "url", "created_at")

    def get_url(self, obj):
        return f"/api/reports/attachments/{obj.pk}/"

    def get_original_name(self, obj):
        # A filename like "ana_reyes_photo.jpg" can identify an anonymous
        # reporter, so staff see a neutral label for anonymous reports.
        if obj.report.report_type == ReportType.ANONYMOUS:
            return f"Evidence {obj.pk}"
        return obj.original_name or f"Evidence {obj.pk}"


class StaffMessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.SerializerMethodField()

    class Meta:
        model = ReportMessage
        fields = (
            "id", "sender_role", "sender_name", "body", "is_internal",
            "created_at", "read_by_student_at", "read_by_staff_at",
        )

    def get_sender_name(self, obj):
        if obj.sender_role == SenderRole.STUDENT:
            # Anonymous or not, staff never learn who the student is from a
            # message either.
            return "Student"
        if obj.sender:
            return obj.sender.display_name
        return obj.sender_name_snapshot or "iCare"


class StudentMessageSerializer(serializers.ModelSerializer):
    """Internal notes are filtered out at the queryset level and never rendered."""

    sender_name = serializers.SerializerMethodField()

    class Meta:
        model = ReportMessage
        fields = ("id", "sender_role", "sender_name", "body", "created_at")

    def get_sender_name(self, obj):
        if obj.sender_role == SenderRole.STUDENT:
            return "You"
        if obj.sender:
            return obj.sender.display_name
        return obj.sender_name_snapshot or "iCare Support"


class MessageCreateSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=5000, trim_whitespace=True)
    is_internal = serializers.BooleanField(default=False, required=False)

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("A message cannot be empty.")
        return value


class StudentReportSerializer(serializers.ModelSerializer):
    """The reporter's own report (list and detail)."""

    reference = serializers.SerializerMethodField()
    category = CategorySerializer(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    type_label = serializers.CharField(source="get_report_type_display", read_only=True)
    attachments = AttachmentSerializer(many=True, read_only=True)
    messages_count = serializers.SerializerMethodField()
    secret_code = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = (
            "id", "report_number", "reference", "tracking_code", "secret_code",
            "report_type", "type_label", "category", "title", "description",
            "status", "status_label", "created_at", "last_activity_at",
            "attachments", "messages_count",
        )

    def get_reference(self, obj):
        return f"#{obj.report_number}"

    def get_messages_count(self, obj):
        annotated = getattr(obj, "visible_messages_count", None)
        if annotated is not None:
            return annotated
        return obj.messages.filter(is_internal=False).count()

    def get_secret_code(self, obj):
        # Set only on the creation response; never stored in plain text and
        # never returned again.
        return getattr(obj, "_plain_secret", None)


class ReportCreateSerializer(serializers.Serializer):
    report_type = serializers.ChoiceField(choices=ReportType.choices)
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.filter(is_active=True)
    )
    title = serializers.CharField(max_length=160, trim_whitespace=True)
    description = serializers.CharField(max_length=5000, trim_whitespace=True)

    def validate_title(self, value):
        if len(value.strip()) < 5:
            raise serializers.ValidationError("Please give the report a short title.")
        return value

    def validate_description(self, value):
        if len(value.strip()) < 10:
            raise serializers.ValidationError(
                "Please describe the concern in a little more detail."
            )
        return value


class InvolvedStaffSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "full_name", "role", "department", "position")


class StaffReportListSerializer(serializers.ModelSerializer):
    reference = serializers.SerializerMethodField()
    category = CategorySerializer(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    reporter = serializers.SerializerMethodField()
    assigned_to_name = serializers.SerializerMethodField()
    assigned_to_account = serializers.SerializerMethodField()

    class Meta:
        model = Report
        # Note: no `submitted_by`. Anonymous reports cannot leak it because the
        # field is absent, not merely hidden.
        fields = (
            "id", "report_number", "reference", "report_type", "category", "title",
            "status", "status_label", "priority", "priority_label", "reporter",
            "assigned_to", "assigned_to_name", "assigned_to_account",
            "assigned_at", "acknowledged_at", "created_at", "last_activity_at",
        )

    def get_reference(self, obj):
        return f"#{obj.report_number}"

    def get_reporter(self, obj):
        request = self.context.get("request")
        return reporter_payload(obj, getattr(request, "user", None))

    def get_assigned_to_name(self, obj):
        return obj.assigned_to.display_name if obj.assigned_to else None

    def get_assigned_to_account(self, obj):
        return obj.assigned_to.username if obj.assigned_to else None


class StaffReportDetailSerializer(StaffReportListSerializer):
    attachments = AttachmentSerializer(many=True, read_only=True)
    status_history = serializers.SerializerMethodField()
    involved_staff = InvolvedStaffSerializer(many=True, read_only=True)
    can_manage = serializers.SerializerMethodField()
    can_acknowledge = serializers.SerializerMethodField()
    assignment_history = serializers.SerializerMethodField()
    priority_history = serializers.SerializerMethodField()

    class Meta(StaffReportListSerializer.Meta):
        fields = StaffReportListSerializer.Meta.fields + (
            "description", "attachments", "status_history", "involved_staff",
            "can_manage", "can_acknowledge", "assignment_history",
            "priority_history", "updated_at", "resolved_at", "closed_at",
        )

    def get_can_manage(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        from reports.permissions import can_manage_report

        return can_manage_report(user, obj)

    def get_can_acknowledge(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(
            user
            and user.is_authenticated
            and obj.assigned_to_id == user.pk
            and obj.acknowledged_at is None
        )

    def get_assignment_history(self, obj):
        # Slice the prefetched list instead of slicing the manager: a sliced
        # queryset ignores the prefetch cache and costs another query.
        return ReportAssignmentSerializer(
            list(obj.assignment_history.all())[:30], many=True
        ).data

    def get_priority_history(self, obj):
        return ReportPriorityChangeSerializer(
            list(obj.priority_history.all())[:30], many=True
        ).data

    def get_status_history(self, obj):
        """
        Status history carries the name of whoever changed the status.

        For an anonymous report the student never gets a name here either — the
        submission entry is written by the student, so rendering it verbatim
        would hand personnel the identity the report was meant to hide. Staff
        actions still show the staff member's name.
        """
        entries = []
        for entry in list(obj.status_history.all())[:20]:
            actor = entry.changed_by
            if obj.report_type == ReportType.ANONYMOUS and (
                entry.changed_by_name == "Anonymous student"
                or (actor is not None and actor.role == Role.STUDENT)
            ):
                actor_name = "Anonymous student"
            elif actor is not None:
                actor_name = actor.display_name
            else:
                actor_name = entry.changed_by_name or None
            entries.append(
                {
                    "from_status": entry.from_status,
                    "to_status": entry.to_status,
                    "note": entry.note,
                    "changed_by": actor_name,
                    "created_at": entry.created_at,
                }
            )
        return entries


class ReportAssignmentSerializer(serializers.ModelSerializer):
    from_user_name = serializers.SerializerMethodField()
    from_user_account = serializers.SerializerMethodField()
    to_user_name = serializers.SerializerMethodField()
    to_user_account = serializers.SerializerMethodField()

    class Meta:
        model = ReportAssignment
        fields = (
            "id", "from_user", "from_user_name", "from_user_account",
            "to_user", "to_user_name", "to_user_account",
            "assigned_by_name", "reason", "created_at",
        )

    def get_from_user_name(self, obj):
        return obj.from_user.display_name if obj.from_user else None

    def get_from_user_account(self, obj):
        return obj.from_user.username if obj.from_user else None

    def get_to_user_name(self, obj):
        return obj.to_user.display_name if obj.to_user else None

    def get_to_user_account(self, obj):
        return obj.to_user.username if obj.to_user else None


class ReportPriorityChangeSerializer(serializers.ModelSerializer):
    from_priority_label = serializers.SerializerMethodField()
    to_priority_label = serializers.SerializerMethodField()

    class Meta:
        model = ReportPriorityChange
        fields = (
            "id", "from_priority", "from_priority_label", "to_priority",
            "to_priority_label", "changed_by_name", "reason", "is_escalation",
            "created_at",
        )

    def get_from_priority_label(self, obj):
        return dict(Priority.choices).get(obj.from_priority, obj.from_priority)

    def get_to_priority_label(self, obj):
        return dict(Priority.choices).get(obj.to_priority, obj.to_priority)


class PriorityUpdateSerializer(serializers.Serializer):
    priority = serializers.ChoiceField(choices=Priority.choices)
    reason = serializers.CharField(max_length=255, allow_blank=False)


class StatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ReportStatus.choices)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True)


class AssignSerializer(serializers.Serializer):
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role__in=STAFF_ROLES, is_active=True),
        allow_null=True,
        required=False,
    )
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True)


class InvolvedStaffUpdateSerializer(serializers.Serializer):
    involved_staff = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(
            role__in=STAFF_ROLES, is_active=True
        ),
        many=True,
        required=False,
    )


def kind_for_filename(name):
    from pathlib import PurePath

    suffix = PurePath(name).suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        return AttachmentKind.IMAGE
    if suffix in {".mp4", ".mov", ".webm"}:
        return AttachmentKind.VIDEO
    if suffix in {".mp3", ".m4a", ".wav", ".aac", ".ogg"}:
        return AttachmentKind.AUDIO
    return AttachmentKind.DOCUMENT


def create_status_entry(report, from_status, to_status, user, note=""):
    if user is not None and report.report_type == ReportType.ANONYMOUS and user.role == Role.STUDENT:
        snapshot = "Anonymous student"
    else:
        snapshot = user.display_name if user is not None else "System"
    return ReportStatusHistory.objects.create(
        report=report,
        from_status=from_status or "",
        to_status=to_status,
        changed_by=user,
        changed_by_name=snapshot,
        note=note,
    )
