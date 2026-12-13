"""Report serializers.

Two separate families, deliberately:

* ``Student*`` — the reporter's own view. Includes the tracking code.
* ``Staff*``   — personnel and administrators. **Never** includes the submitting
  user for an anonymous report; the only reporter information is the payload
  from ``permissions.reporter_payload``.

Keeping them apart (rather than one serializer with conditional fields) means a
mistake cannot quietly expose a field: the field simply does not exist.
"""

from rest_framework import serializers

from accounts.departments import Department, label as department_label
from accounts.models import Notification, Role, User
from reports.status_text import describe as describe_status
from reports.status_text import timeline_payload
from reports.models import (
    CLOSED_REPORT_STATUSES,
    OPEN_STATUSES,
    AttachmentKind,
    Category,
    DepartmentRole,
    InvolvementStatus,
    Priority,
    Report,
    ReportAttachment,
    ReportDepartment,
    ReportMessage,
    ReportPriorityChange,
    ReportStatus,
    ReportStatusHistory,
    ReportType,
    SenderRole,
)
from reports.permissions import (
    can_add_internal_note,
    can_decide_coordination,
    can_request_coordination,
    can_reply,
    can_update_status,
    can_view_report,
    reporter_payload,
)


def _department_options():
    return list(Department.choices)


class CategorySerializer(serializers.ModelSerializer):
    departments = serializers.SerializerMethodField()
    department_names = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ("id", "name", "slug", "icon", "order", "departments", "department_names")

    def get_departments(self, obj):
        return obj.departments

    def get_department_names(self, obj):
        return [department_label(code) for code in obj.departments]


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
    sender_department_name = serializers.SerializerMethodField()

    class Meta:
        model = ReportMessage
        fields = (
            "id", "sender_role", "sender_name", "sender_department",
            "sender_department_name", "body", "is_internal",
            "created_at", "read_by_student_at", "read_by_staff_at",
        )

    def get_sender_name(self, obj):
        if obj.sender_role == SenderRole.STUDENT:
            # Anonymous or not, staff never learn who the student is from a
            # message either. The conversation is with "the student".
            return "Student"
        if obj.sender:
            return obj.sender.display_name
        return obj.sender_name_snapshot or "iCare"

    def get_sender_department_name(self, obj):
        return department_label(obj.sender_department)


class StudentMessageSerializer(serializers.ModelSerializer):
    """Internal notes are filtered out at the queryset level and never rendered."""

    sender_name = serializers.SerializerMethodField()
    sender_department_name = serializers.SerializerMethodField()

    class Meta:
        model = ReportMessage
        fields = (
            "id", "sender_role", "sender_name", "sender_department_name",
            "body", "created_at",
        )

    def get_sender_name(self, obj):
        if obj.sender_role == SenderRole.STUDENT:
            return "You"
        return self.get_sender_department_name(obj) or "iCare"

    def get_sender_department_name(self, obj):
        return department_label(obj.sender_department)


class DepartmentInvolvementSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(
        source="department_label", read_only=True
    )
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    requested_by_name = serializers.SerializerMethodField()
    can_decide = serializers.SerializerMethodField()

    class Meta:
        model = ReportDepartment
        fields = (
            "id", "department", "department_name", "role", "role_label", "status",
            "status_label", "reason", "requested_by_name", "created_at",
            "decided_at", "decision_note", "can_decide",
        )

    def get_requested_by_name(self, obj):
        return obj.requested_by.display_name if obj.requested_by else None

    def get_can_decide(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and can_decide_coordination(user, obj))


class CoordinationInvitationSerializer(DepartmentInvolvementSerializer):
    """An invitation, with enough of its report to act on it from an inbox.

    The invited office cannot open the report until it accepts, so the inbox row
    has to carry the reference and title itself.
    """

    report_id = serializers.IntegerField(source="report.pk", read_only=True)
    report_reference = serializers.CharField(source="report.reference", read_only=True)
    report_title = serializers.CharField(source="report.title", read_only=True)
    report_status = serializers.CharField(source="report.status", read_only=True)

    class Meta(DepartmentInvolvementSerializer.Meta):
        fields = DepartmentInvolvementSerializer.Meta.fields + (
            "report_id", "report_reference", "report_title", "report_status",
        )


class StaffConversationSerializer(serializers.ModelSerializer):
    """One conversation per report — the staff view of its message thread.

    A conversation has no row of its own: it is the thread on the report, closed
    by the report's own lifecycle. That keeps closure from deleting anything and
    makes a duplicate conversation for the same report impossible.
    """

    reference = serializers.SerializerMethodField()
    category_names = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    reporter = serializers.SerializerMethodField()
    department = serializers.CharField(source="owning_department", read_only=True)
    department_name = serializers.SerializerMethodField()
    is_closed = serializers.SerializerMethodField()
    message_count = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()
    can_reply = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = Report
        # As in the report list, `submitted_by` is absent rather than hidden:
        # an anonymous reporter cannot leak through a conversation row.
        fields = (
            "id", "report_number", "reference", "title", "report_type",
            "category_names", "department", "department_name", "status",
            "status_label", "priority", "reporter", "is_closed", "message_count",
            "unread_count", "can_reply", "last_message", "last_activity_at",
            "created_at",
        )

    def get_reference(self, obj):
        return f"#{obj.report_number}"

    def get_category_names(self, obj):
        return [category.name for category in obj.categories.all()]

    def get_department_name(self, obj):
        return obj.owning_department_label

    def get_reporter(self, obj):
        request = self.context.get("request")
        return reporter_payload(obj, getattr(request, "user", None))

    def get_is_closed(self, obj):
        return obj.status in CLOSED_REPORT_STATUSES

    def get_message_count(self, obj):
        annotated = getattr(obj, "thread_message_count", None)
        return annotated if annotated is not None else obj.messages.count()

    def get_unread_count(self, obj):
        annotated = getattr(obj, "thread_unread_count", None)
        if annotated is not None:
            return annotated
        return obj.messages.filter(
            sender_role=SenderRole.STUDENT, read_by_staff_at__isnull=True
        ).count()

    def get_can_reply(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        return can_reply(user, obj) and obj.status not in CLOSED_REPORT_STATUSES

    def get_last_message(self, obj):
        if hasattr(obj, "last_message_at"):
            if not obj.last_message_at:
                return None
            role = getattr(obj, "last_message_role", "") or ""
            return {
                "body": getattr(obj, "last_message_body", "") or "",
                "created_at": obj.last_message_at,
                "sender_role": role,
                "sender_name": (
                    "Student"
                    if role == SenderRole.STUDENT
                    else (getattr(obj, "last_message_sender", "") or "iCare")
                ),
                "is_internal": bool(getattr(obj, "last_message_internal", False)),
            }

        message = obj.messages.select_related("sender").order_by("-created_at").first()
        if message is None:
            return None
        payload = StaffMessageSerializer(message).data
        return {
            "body": payload["body"],
            "created_at": payload["created_at"],
            "sender_role": payload["sender_role"],
            "sender_name": payload["sender_name"],
            "is_internal": payload["is_internal"],
        }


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
    categories = CategorySerializer(many=True, read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    type_label = serializers.CharField(source="get_report_type_display", read_only=True)
    department = serializers.CharField(source="owning_department", read_only=True)
    department_name = serializers.SerializerMethodField()
    departments = serializers.SerializerMethodField()
    attachments = AttachmentSerializer(many=True, read_only=True)
    messages_count = serializers.SerializerMethodField()
    unread_messages = serializers.SerializerMethodField()
    is_closed = serializers.SerializerMethodField()
    status_meaning = serializers.SerializerMethodField()
    status_timeline = serializers.SerializerMethodField()
    follow_up_of = serializers.SerializerMethodField()
    follow_ups = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = (
            "id", "report_number", "reference", "tracking_code",
            "report_type", "type_label", "categories", "title", "description",
            "status", "status_label", "department", "department_name",
            "departments", "staff_involved", "created_at", "last_activity_at",
            "attachments", "messages_count", "unread_messages", "is_closed",
            "status_meaning", "status_timeline", "follow_up_of", "follow_ups",
        )

    def get_follow_up_of(self, obj):
        """The earlier report this one follows up on, in the student's words."""
        parent = obj.related_report
        if parent is None:
            return None
        return {
            "id": parent.pk,
            "reference": f"#{parent.report_number}",
            "title": parent.title,
            "status": parent.status,
        }

    def get_follow_ups(self, obj):
        """Reports the student submitted later about this one."""
        return [
            {
                "id": child.pk,
                "reference": f"#{child.report_number}",
                "title": child.title,
                "status": child.status,
            }
            for child in obj.follow_ups.all()
        ]

    def get_reference(self, obj):
        return f"#{obj.report_number}"

    def get_department_name(self, obj):
        return obj.owning_department_label

    def get_departments(self, obj):
        """The offices on the case, as the reporter may see them."""
        return [
            {"code": row.department, "name": row.department_label}
            for row in obj.involvements.all()
            if row.status == InvolvementStatus.ACTIVE
        ]

    def get_messages_count(self, obj):
        annotated = getattr(obj, "visible_messages_count", None)
        if annotated is not None:
            return annotated
        return obj.messages.filter(is_internal=False).count()

    def get_unread_messages(self, obj):
        """Staff replies the student has not opened yet."""
        annotated = getattr(obj, "unread_messages_count", None)
        if annotated is not None:
            return annotated
        return obj.messages.filter(
            is_internal=False,
            sender_role=SenderRole.STAFF,
            read_by_student_at__isnull=True,
        ).count()

    def get_is_closed(self, obj):
        return obj.status in CLOSED_REPORT_STATUSES

    def get_status_meaning(self, obj):
        """What the current status means, in the reporter's language."""
        return describe_status(obj.status)

    def get_status_timeline(self, obj):
        """Every status change, oldest first, without internal notes."""
        return timeline_payload(obj.status_history.all())


class ReportCreateSerializer(serializers.Serializer):
    report_type = serializers.ChoiceField(choices=ReportType.choices)
    # One or more tags. They decide which offices receive the report, so at
    # least one is required.
    categories = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.filter(is_active=True),
        many=True,
        allow_empty=False,
    )
    title = serializers.CharField(max_length=160, trim_whitespace=True)
    description = serializers.CharField(max_length=5000, trim_whitespace=True)
    staff_involved = serializers.BooleanField(default=False)
    # A follow-up points at one of the student's own earlier reports. The view
    # checks the ownership; this only ensures the id is a real report.
    related_report = serializers.PrimaryKeyRelatedField(
        queryset=Report.objects.all(), required=False, allow_null=True
    )
    # Single-tag clients (older builds) still work; the value is folded into
    # ``categories`` before validation completes.
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.filter(is_active=True),
        required=False,
        write_only=True,
    )

    def to_internal_value(self, data):
        # ``categories`` may arrive as repeated form fields.
        if hasattr(data, "getlist"):
            values = data.getlist("categories")
            if not values and data.get("category"):
                values = [data.get("category")]
            if values:
                data = data.copy()
                data.setlist("categories", values)
        return super().to_internal_value(data)

    def validate_categories(self, value):
        seen = []
        for category in value:
            if category.pk not in [item.pk for item in seen]:
                seen.append(category)
        if not seen:
            raise serializers.ValidationError("Choose at least one tag.")
        return seen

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
    categories = CategorySerializer(many=True, read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    department = serializers.CharField(source="owning_department", read_only=True)
    department_name = serializers.SerializerMethodField()
    reporter = serializers.SerializerMethodField()
    awaiting_my_office = serializers.SerializerMethodField()
    follow_up_of = serializers.SerializerMethodField()

    class Meta:
        model = Report
        # Note: no `submitted_by`. Anonymous reports cannot leak it because the
        # field is absent, not merely hidden.
        fields = (
            "id", "report_number", "reference", "report_type", "categories",
            "title", "status", "status_label", "priority", "priority_label",
            "department", "department_name", "staff_involved", "reporter",
            "awaiting_my_office", "follow_up_of", "created_at", "last_activity_at",
        )

    def get_follow_up_of(self, obj):
        """The earlier report this one continues, when the reader may see it.

        An anonymous report never names its parent: the link would carry the
        parent's reference, title and status into a case whose author chose to
        stay unnamed. A confidential parent is also withheld from an office that
        is not on that parent's case.
        """
        parent = obj.related_report
        if parent is None or obj.report_type == ReportType.ANONYMOUS:
            return None
        user = self._user()
        if user is None or not can_view_report(user, parent):
            return None
        return {
            "id": parent.pk,
            "reference": f"#{parent.report_number}",
            "title": parent.title,
            "status": parent.status,
        }

    def _user(self):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return user if getattr(user, "is_authenticated", False) else None

    def get_reference(self, obj):
        return f"#{obj.report_number}"

    def get_department_name(self, obj):
        return obj.owning_department_label

    def get_reporter(self, obj):
        return reporter_payload(obj, self._user())

    def get_awaiting_my_office(self, obj):
        """True when this account's office has an unanswered invitation."""
        user = self._user()
        if not user or not getattr(user, "department", ""):
            return False
        rows = getattr(obj, "_prefetched_objects_cache", {}).get("involvements")
        if rows is not None:
            return any(
                row.department == user.department
                and row.status == InvolvementStatus.PENDING
                for row in rows
            )
        return obj.involvements.filter(
            department=user.department, status=InvolvementStatus.PENDING
        ).exists()


class StaffReportDetailSerializer(StaffReportListSerializer):
    attachments = AttachmentSerializer(many=True, read_only=True)
    status_history = serializers.SerializerMethodField()
    priority_history = serializers.SerializerMethodField()
    departments = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    follow_ups = serializers.SerializerMethodField()

    class Meta(StaffReportListSerializer.Meta):
        fields = StaffReportListSerializer.Meta.fields + (
            "description", "attachments", "status_history", "priority_history",
            "departments", "permissions", "updated_at", "resolved_at", "closed_at",
            "follow_ups",
        )

    def get_follow_ups(self, obj):
        """Later reports on this one, limited to what the reader may open."""
        user = self._user()
        rows = []
        for child in obj.follow_ups.all():
            if child.report_type == ReportType.ANONYMOUS:
                continue
            if user is None or not can_view_report(user, child):
                continue
            rows.append(
                {
                    "id": child.pk,
                    "reference": f"#{child.report_number}",
                    "title": child.title,
                    "status": child.status,
                }
            )
        return rows

    def get_departments(self, obj):
        rows = getattr(obj, "_prefetched_objects_cache", {}).get("involvements")
        if rows is None:
            rows = obj.involvements.all()
        return DepartmentInvolvementSerializer(
            rows, many=True, context=self.context
        ).data

    def get_permissions(self, obj):
        user = self._user()
        if not user:
            return {}
        return {
            "can_update_status": can_update_status(user, obj),
            "can_reply": can_reply(user, obj),
            "can_add_internal_note": can_add_internal_note(user, obj),
            "can_request_coordination": can_request_coordination(user, obj),
            "is_owner": user.role == Role.ADMIN
            or user.department == obj.owning_department,
        }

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


class CoordinationCreateSerializer(serializers.Serializer):
    department = serializers.ChoiceField(choices=Department.choices)
    reason = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)


class CoordinationDecisionSerializer(serializers.Serializer):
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
