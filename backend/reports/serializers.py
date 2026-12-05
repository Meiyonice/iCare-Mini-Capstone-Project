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
from accounts.permissions import has_permission
from reports.models import (
    CLOSED_REPORT_STATUSES,
    AssignmentStatus,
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
    ReportTransfer,
    ReportType,
    SenderRole,
    TransferStatus,
)
from reports.permissions import can_manage_report, reporter_payload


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


class StaffConversationSerializer(serializers.ModelSerializer):
    """One conversation per report — the staff view of its message thread.

    A conversation has no row of its own and no separate identifier: it is the
    thread on the report, closed by the report's own lifecycle. That keeps
    closure from deleting anything and makes a duplicate conversation for the
    same report impossible.
    """

    reference = serializers.SerializerMethodField()
    category_name = serializers.CharField(source="category.name", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    reporter = serializers.SerializerMethodField()
    assigned_to_name = serializers.SerializerMethodField()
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
            "category_name", "status", "status_label", "priority", "reporter",
            "assigned_to", "assigned_to_name", "is_closed", "message_count",
            "unread_count", "can_reply", "last_message", "last_activity_at",
            "created_at",
        )

    def get_reference(self, obj):
        return f"#{obj.report_number}"

    def get_reporter(self, obj):
        request = self.context.get("request")
        return reporter_payload(obj, getattr(request, "user", None))

    def get_assigned_to_name(self, obj):
        return obj.assigned_to.display_name if obj.assigned_to else None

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
        return can_manage_report(user, obj) and obj.status not in CLOSED_REPORT_STATUSES

    def get_last_message(self, obj):
        # The list view annotates the newest message so a page of conversations
        # costs one query; the detail view falls back to a single lookup here.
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
    # Personnel involved in the concern. This is the report's exclusion list.
    # The queryset deliberately does not filter on ``is_active``: an account may
    # be disabled between the moment the student loaded the list and the moment
    # they submit, and that must not silently drop a safeguarding exclusion.
    involved_staff = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role__in=STAFF_ROLES),
        many=True,
        required=False,
    )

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
    role_label = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = User
        fields = (
            "id", "username", "full_name", "role", "role_label", "department",
            "position", "is_active",
        )


class StaffReportListSerializer(serializers.ModelSerializer):
    reference = serializers.SerializerMethodField()
    category = CategorySerializer(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    assignment_status_label = serializers.CharField(
        source="get_assignment_status_display", read_only=True
    )
    reporter = serializers.SerializerMethodField()
    assigned_to_name = serializers.SerializerMethodField()
    assigned_to_account = serializers.SerializerMethodField()
    can_claim = serializers.SerializerMethodField()
    can_release = serializers.SerializerMethodField()
    transfer_pending = serializers.SerializerMethodField()

    class Meta:
        model = Report
        # Note: no `submitted_by`. Anonymous reports cannot leak it because the
        # field is absent, not merely hidden.
        fields = (
            "id", "report_number", "reference", "report_type", "category", "title",
            "status", "status_label", "priority", "priority_label", "reporter",
            "assigned_to", "assigned_to_name", "assigned_to_account",
            "assigned_at", "acknowledged_at", "assignment_status",
            "assignment_status_label", "can_claim", "can_release",
            "transfer_pending", "created_at", "last_activity_at",
        )

    def _user(self):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return user if getattr(user, "is_authenticated", False) else None

    def get_reference(self, obj):
        return f"#{obj.report_number}"

    def get_reporter(self, obj):
        return reporter_payload(obj, self._user())

    def get_assigned_to_name(self, obj):
        return obj.assigned_to.display_name if obj.assigned_to else None

    def get_assigned_to_account(self, obj):
        return obj.assigned_to.username if obj.assigned_to else None

    def get_can_claim(self, obj):
        from reports.permissions import can_claim_report

        user = self._user()
        return bool(user and can_claim_report(user, obj))

    def get_can_release(self, obj):
        user = self._user()
        return bool(
            user
            and obj.assigned_to_id == user.pk
            and has_permission(user, "reports.release")
        )

    def get_transfer_pending(self, obj):
        transfers = getattr(obj, "transfers", None)
        if transfers is not None:
            return any(t.status == TransferStatus.PENDING for t in transfers.all())
        return obj.transfers.filter(status=TransferStatus.PENDING).exists()


class StaffReportDetailSerializer(StaffReportListSerializer):
    attachments = AttachmentSerializer(many=True, read_only=True)
    status_history = serializers.SerializerMethodField()
    involved_staff = InvolvedStaffSerializer(many=True, read_only=True)
    can_manage = serializers.SerializerMethodField()
    can_acknowledge = serializers.SerializerMethodField()
    assignment_history = serializers.SerializerMethodField()
    priority_history = serializers.SerializerMethodField()
    pending_transfer = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    class Meta(StaffReportListSerializer.Meta):
        fields = StaffReportListSerializer.Meta.fields + (
            "description", "attachments", "status_history", "involved_staff",
            "can_manage", "can_acknowledge", "assignment_history",
            "priority_history", "updated_at", "resolved_at", "closed_at",
            "pending_transfer", "permissions",
        )

    def get_pending_transfer(self, obj):
        transfers = getattr(obj, "transfers", None)
        if transfers is not None:
            candidates = transfers.all()
        else:
            candidates = obj.transfers.all()
        pending = [t for t in candidates if t.status == TransferStatus.PENDING]
        if not pending:
            return None
        return ReportTransferSerializer(
            pending[0], context=self.context
        ).data

    def get_permissions(self, obj):
        user = self._user()
        if not user:
            return {}
        from reports.permissions import can_claim_report

        return {
            "can_claim": can_claim_report(user, obj),
            "can_release": obj.assigned_to_id == user.pk
            and has_permission(user, "reports.release"),
            "can_request_transfer": obj.assigned_to_id == user.pk
            and has_permission(user, "reports.request_transfer"),
            "can_reassign": has_permission(user, "oversight.reassign"),
            "can_escalate": has_permission(user, "investigation.escalate"),
            "can_request_update": has_permission(user, "oversight.request_updates"),
        }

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
    action_label = serializers.CharField(source="get_action_display", read_only=True)
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = ReportAssignment
        fields = (
            "id", "from_user", "from_user_name", "from_user_account",
            "to_user", "to_user_name", "to_user_account",
            "assigned_by_name", "action", "action_label", "reason",
            "created_at", "ended_at", "end_reason", "is_current",
        )

    def get_is_current(self, obj):
        return obj.ended_at is None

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
    # Inactive accounts are accepted on purpose: an existing exclusion must stay
    # enforceable after an account is disabled, and re-saving the list must not
    # quietly drop it. Student accounts are never valid exclusions.
    involved_staff = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role__in=STAFF_ROLES),
        many=True,
        required=False,
    )


class ReleaseSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)


class TransferCreateSerializer(serializers.Serializer):
    to_user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role__in=STAFF_ROLES),
        allow_null=False,
    )
    reason = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)


class TransferDecisionSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=255, required=False, allow_blank=True)


class ReportTransferSerializer(serializers.ModelSerializer):
    from_user_name = serializers.SerializerMethodField()
    to_user_name = serializers.SerializerMethodField()
    requested_by_name = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    report_reference = serializers.SerializerMethodField()
    report_title = serializers.SerializerMethodField()
    report_status = serializers.SerializerMethodField()
    can_accept = serializers.SerializerMethodField()
    can_decline = serializers.SerializerMethodField()
    can_cancel = serializers.SerializerMethodField()

    class Meta:
        model = ReportTransfer
        fields = (
            "id", "report", "report_reference", "report_title", "report_status",
            "from_user", "from_user_name", "to_user", "to_user_name",
            "requested_by", "requested_by_name", "reason", "status",
            "status_label", "created_at", "decided_at", "decision_note",
            "can_accept", "can_decline", "can_cancel",
        )

    def _user(self):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return user if getattr(user, "is_authenticated", False) else None

    def get_from_user_name(self, obj):
        return obj.from_user.display_name if obj.from_user else None

    def get_to_user_name(self, obj):
        return obj.to_user.display_name if obj.to_user else None

    def get_requested_by_name(self, obj):
        return obj.requested_by.display_name if obj.requested_by else None

    def get_report_reference(self, obj):
        return f"#{obj.report.report_number}"

    def get_report_title(self, obj):
        return obj.report.title

    def get_report_status(self, obj):
        return obj.report.status

    def _pending(self, obj):
        return obj.status == TransferStatus.PENDING

    def get_can_accept(self, obj):
        user = self._user()
        return bool(
            user
            and self._pending(obj)
            and obj.to_user_id == user.pk
            and has_permission(user, "reports.accept_transfer")
        )

    def get_can_decline(self, obj):
        user = self._user()
        return bool(
            user
            and self._pending(obj)
            and obj.to_user_id == user.pk
            and has_permission(user, "reports.decline_transfer")
        )

    def get_can_cancel(self, obj):
        user = self._user()
        if not user or not self._pending(obj):
            return False
        return bool(
            obj.requested_by_id == user.pk
            or has_permission(user, "oversight.reassign")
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
