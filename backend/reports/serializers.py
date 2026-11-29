"""
Report serializers.

Two separate families, deliberately:

* ``Student*`` — the reporter's own view. Includes the tracking code.
* ``Staff*``   — personnel and administrators. **Never** includes the submitting
  user for an anonymous report; the only reporter information is the payload
  from ``permissions.reporter_payload``.

Keeping them apart (rather than one serializer with conditional fields) means a
mistake cannot quietly expose a field: the field simply does not exist.
"""

from rest_framework import serializers

from accounts.models import Role, User
from reports.models import (
    AttachmentKind,
    Category,
    Report,
    ReportAttachment,
    ReportMessage,
    ReportStatus,
    ReportStatusHistory,
    ReportType,
    SenderRole,
)
from reports.permissions import reporter_payload


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "slug", "icon", "order", "is_active")


class AttachmentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = ReportAttachment
        fields = ("id", "kind", "original_name", "mime_type", "size_bytes", "url", "created_at")

    def get_url(self, obj):
        return f"/api/reports/attachments/{obj.pk}/"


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
        return obj.sender.display_name if obj.sender else "iCare"


class StudentMessageSerializer(serializers.ModelSerializer):
    """Internal notes are filtered out at the queryset level and never rendered."""

    sender_name = serializers.SerializerMethodField()

    class Meta:
        model = ReportMessage
        fields = ("id", "sender_role", "sender_name", "body", "created_at")

    def get_sender_name(self, obj):
        if obj.sender_role == SenderRole.STUDENT:
            return "You"
        return obj.sender.display_name if obj.sender else "iCare Support"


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

    class Meta:
        model = Report
        fields = (
            "id", "report_number", "reference", "tracking_code", "report_type",
            "type_label", "category", "title", "description", "status",
            "status_label", "created_at", "last_activity_at", "attachments",
            "messages_count",
        )

    def get_reference(self, obj):
        return f"#{obj.report_number}"

    def get_messages_count(self, obj):
        return obj.messages.filter(is_internal=False).count()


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


class StaffReportListSerializer(serializers.ModelSerializer):
    reference = serializers.SerializerMethodField()
    category = CategorySerializer(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    reporter = serializers.SerializerMethodField()
    assigned_to_name = serializers.SerializerMethodField()

    class Meta:
        model = Report
        # Note: no `submitted_by`. Anonymous reports cannot leak it because the
        # field is absent, not merely hidden.
        fields = (
            "id", "report_number", "reference", "report_type", "category", "title",
            "status", "status_label", "reporter", "assigned_to", "assigned_to_name",
            "created_at", "last_activity_at",
        )

    def get_reference(self, obj):
        return f"#{obj.report_number}"

    def get_reporter(self, obj):
        return reporter_payload(obj)

    def get_assigned_to_name(self, obj):
        return obj.assigned_to.display_name if obj.assigned_to else None


class StaffReportDetailSerializer(StaffReportListSerializer):
    attachments = AttachmentSerializer(many=True, read_only=True)
    status_history = serializers.SerializerMethodField()

    class Meta(StaffReportListSerializer.Meta):
        fields = StaffReportListSerializer.Meta.fields + (
            "description", "attachments", "status_history", "updated_at",
            "resolved_at", "closed_at",
        )

    def get_status_history(self, obj):
        """
        Status history carries the name of whoever changed the status.

        For an anonymous report the student never gets a name here either — the
        submission entry is written by the student, so rendering it verbatim
        would hand personnel the identity the report was meant to hide. Staff
        actions still show the staff member's name.
        """
        entries = []
        for entry in obj.status_history.all()[:20]:
            actor = entry.changed_by
            if actor is None:
                actor_name = None
            elif obj.report_type == ReportType.ANONYMOUS and actor.role == Role.STUDENT:
                actor_name = "Anonymous student"
            else:
                actor_name = actor.display_name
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


class StatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ReportStatus.choices)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True)


class AssignSerializer(serializers.Serializer):
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role__in=[Role.PERSONNEL, Role.ADMIN], is_active=True),
        allow_null=True,
        required=False,
    )
    note = serializers.CharField(max_length=255, required=False, allow_blank=True)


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
    return ReportStatusHistory.objects.create(
        report=report, from_status=from_status or "", to_status=to_status,
        changed_by=user, note=note,
    )
