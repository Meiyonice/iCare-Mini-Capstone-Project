import secrets
import uuid
from pathlib import Path

from django.db import models, transaction
from django.utils import timezone

from reports.validators import validate_attachment

TRACKING_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no I/O/0/1 lookalikes


def generate_tracking_code(length=10):
    chars = [secrets.choice(TRACKING_ALPHABET) for _ in range(length)]
    return "".join(chars[:5]) + "-" + "".join(chars[5:])


def generate_secret_code(length=14):
    """A one-time secret shown at submission; only its hash is stored."""
    return "".join(secrets.choice(TRACKING_ALPHABET) for _ in range(length))


class Category(models.Model):
    """Report categories, managed by the administrator."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    icon = models.CharField(
        max_length=40,
        blank=True,
        help_text="Icon key used by the mobile and web apps, e.g. 'bullying'.",
    )
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    # Used only as an assignment recommendation signal, never as an automatic
    # routing rule.
    default_department = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name


class ReportType(models.TextChoices):
    ANONYMOUS = "anonymous", "Anonymous"
    CONFIDENTIAL = "confidential", "Confidential"


class ReportStatus(models.TextChoices):
    SUBMITTED = "submitted", "Submitted"
    UNDER_REVIEW = "under_review", "In Review"
    IN_PROGRESS = "in_progress", "In Progress"
    AWAITING_INFO = "awaiting_info", "Awaiting Additional Information"
    RESOLVED = "resolved", "Resolved"
    CLOSED = "closed", "Closed"


# A report in one of these states needs no further staff action, so its
# conversation is closed. This is the single definition used by the API.
CLOSED_REPORT_STATUSES = {ReportStatus.RESOLVED, ReportStatus.CLOSED}


class AssignmentStatus(models.TextChoices):
    """Where a report sits in the *assignment* workflow.

    Deliberately separate from ``ReportStatus`` (the investigation workflow):
    releasing or transferring a report must never reset its investigation
    progress, and moving a report to "in progress" must never look like a
    change of handler.
    """

    UNASSIGNED = "unassigned", "Unassigned"
    ASSIGNED = "assigned", "Assigned"
    TRANSFER_PENDING = "transfer_pending", "Transfer pending"
    REQUIRES_INDEPENDENT = (
        "requires_independent",
        "Requires independent assignment",
    )


class Priority(models.TextChoices):
    """Manual assessment only — keywords never set a report's priority."""

    CRITICAL = "critical", "Critical"
    HIGH = "high", "High"
    NORMAL = "normal", "Normal"
    LOW = "low", "Low"


class ReportSequence(models.Model):
    """Single row, so report numbers are unique and gap-free under concurrency."""

    last_number = models.PositiveIntegerField(default=1000)

    def __str__(self):
        return f"last report number: {self.last_number}"


class Report(models.Model):
    report_number = models.PositiveIntegerField(unique=True, editable=False)
    tracking_code = models.CharField(max_length=16, unique=True, editable=False)

    # Anonymous credential: the student is shown this secret once at submission.
    # Only a password hash is stored, so a database reader cannot recover it.
    secret_hash = models.CharField(max_length=128, blank=True, editable=False)

    report_type = models.CharField(max_length=20, choices=ReportType.choices)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="reports")

    title = models.CharField(max_length=160)
    description = models.TextField(max_length=5000)
    status = models.CharField(
        max_length=24, choices=ReportStatus.choices, default=ReportStatus.SUBMITTED
    )
    priority = models.CharField(
        max_length=10, choices=Priority.choices, default=Priority.NORMAL, db_index=True
    )

    # Always stored, so the submitting student can see the report in My Reports
    # and hold a conversation. Staff-facing serializers never include it for
    # anonymous reports — see reports/serializers.py.
    submitted_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="reports_submitted"
    )
    assigned_to = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reports_assigned",
    )
    assigned_at = models.DateTimeField(
        null=True, blank=True, help_text="When the current assignment was made."
    )
    # Assignment workflow state. Kept in step with ``assigned_to`` by
    # reports.services so a report can never read as both assigned and poolable.
    assignment_status = models.CharField(
        max_length=24,
        choices=AssignmentStatus.choices,
        default=AssignmentStatus.UNASSIGNED,
        db_index=True,
    )
    acknowledged_at = models.DateTimeField(
        null=True, blank=True, help_text="When the assignee confirmed receipt."
    )
    acknowledged_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reports_acknowledged",
    )

    # Report-specific exclusion list. Anyone named here must never see this
    # report, even as an administrator, and cannot claim, receive or be
    # notified about it. Set by the student at submission and never cleared by
    # inactivity, role changes, release, transfer or oversight actions.
    involved_staff = models.ManyToManyField(
        "accounts.User",
        blank=True,
        related_name="reports_involved_in",
        help_text="Staff members who are the subject of this report and must be excluded.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_activity_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["report_type"]),
            models.Index(fields=["assigned_to", "status"]),
        ]

    def __str__(self):
        return f"Report #{self.report_number} — {self.title}"

    @property
    def reference(self):
        return f"#{self.report_number}"

    def save(self, *args, **kwargs):
        if self._state.adding:
            with transaction.atomic():
                sequence, _ = ReportSequence.objects.select_for_update().get_or_create(
                    pk=1, defaults={"last_number": 1000}
                )
                if not self.report_number:
                    sequence.last_number += 1
                    sequence.save(update_fields=["last_number"])
                    self.report_number = sequence.last_number
                if not self.tracking_code:
                    while True:
                        code = generate_tracking_code()
                        if not Report.objects.filter(tracking_code=code).exists():
                            self.tracking_code = code
                            break
        super().save(*args, **kwargs)

    @property
    def is_anonymous(self):
        return self.report_type == ReportType.ANONYMOUS

    def touch(self):
        self.last_activity_at = timezone.now()
        self.save(update_fields=["last_activity_at", "updated_at"])


class AssignmentAction(models.TextChoices):
    """Why an assignment-history row exists."""

    ASSIGN = "assign", "Assigned by oversight"
    REASSIGN = "reassign", "Reassigned by oversight"
    CLAIM = "claim", "Claimed from the pool"
    RELEASE = "release", "Released to the pool"
    TRANSFER_ACCEPT = "transfer_accept", "Transfer accepted"


class ReportAssignment(models.Model):
    """Append-only assignment history. Reassignment never overwrites a row.

    The row whose ``ended_at`` is null is the report's active assignment. A
    partial unique constraint allows exactly one of those per report, so two
    simultaneously claimed assignments cannot both be stored even if two
    requests race the report row update.
    """

    report = models.ForeignKey(
        Report, on_delete=models.CASCADE, related_name="assignment_history"
    )
    from_user = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignment_handoffs_from",
    )
    to_user = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignment_handoffs_to",
    )
    assigned_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignments_made",
    )
    assigned_by_name = models.CharField(max_length=150, blank=True)
    action = models.CharField(
        max_length=24, choices=AssignmentAction.choices, default=AssignmentAction.ASSIGN
    )
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # The assignment stays on the report's history after it ends; only the
    # current one has no end timestamp.
    ended_at = models.DateTimeField(null=True, blank=True)
    ended_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignments_ended",
    )
    end_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Report assignment"
        verbose_name_plural = "Report assignment history"
        constraints = [
            models.UniqueConstraint(
                fields=["report"],
                condition=models.Q(ended_at__isnull=True),
                name="unique_active_assignment_per_report",
            )
        ]

    def __str__(self):
        target = self.to_user.display_name if self.to_user else "unassigned"
        return f"#{self.report.report_number} → {target}"


class TransferStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    ACCEPTED = "accepted", "Accepted"
    DECLINED = "declined", "Declined"
    CANCELLED = "cancelled", "Cancelled"


class ReportTransfer(models.Model):
    """A request to move a report to another handler.

    The current handler keeps the report while the request is pending; ownership
    only changes when the recipient accepts. The partial unique constraint keeps
    at most one pending request per report, so two transfers cannot race each
    other into existence.
    """

    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="transfers")
    from_user = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="transfers_sent",
    )
    to_user = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="transfers_received",
    )
    requested_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="transfers_requested",
    )
    reason = models.CharField(max_length=255)
    status = models.CharField(
        max_length=12, choices=TransferStatus.choices,
        default=TransferStatus.PENDING, db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="transfer_decisions",
    )
    decision_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Report transfer"
        verbose_name_plural = "Report transfers"
        constraints = [
            models.UniqueConstraint(
                fields=["report"],
                condition=models.Q(status="pending"),
                name="unique_pending_transfer_per_report",
            )
        ]
        indexes = [models.Index(fields=["status", "-created_at"])]

    def __str__(self):
        return f"#{self.report.report_number} transfer ({self.status})"

    @property
    def is_pending(self):
        return self.status == TransferStatus.PENDING


class ReportPriorityChange(models.Model):
    """Priority changes and escalations, kept as their own history."""

    report = models.ForeignKey(
        Report, on_delete=models.CASCADE, related_name="priority_history"
    )
    from_priority = models.CharField(max_length=10, choices=Priority.choices, blank=True)
    to_priority = models.CharField(max_length=10, choices=Priority.choices)
    changed_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL
    )
    changed_by_name = models.CharField(max_length=150, blank=True)
    reason = models.CharField(max_length=255)
    is_escalation = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Report priority change"
        verbose_name_plural = "Report priority history"

    def __str__(self):
        return f"#{self.report.report_number}: {self.from_priority} → {self.to_priority}"


def attachment_upload_path(instance, filename):
    suffix = Path(filename).suffix.lower()
    return f"reports/{instance.report_id}/{uuid.uuid4().hex}{suffix}"


class AttachmentKind(models.TextChoices):
    IMAGE = "image", "Image"
    VIDEO = "video", "Video"
    AUDIO = "audio", "Audio"
    DOCUMENT = "document", "Document"


class ReportAttachment(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="attachments")
    kind = models.CharField(
        max_length=16, choices=AttachmentKind.choices, default=AttachmentKind.IMAGE
    )
    file = models.FileField(upload_to=attachment_upload_path, validators=[validate_attachment])
    original_name = models.CharField(max_length=255, blank=True)
    mime_type = models.CharField(max_length=120, blank=True)
    size_bytes = models.PositiveIntegerField(default=0)
    uploaded_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return self.original_name or Path(self.file.name).name


class SenderRole(models.TextChoices):
    STUDENT = "student", "Student"
    STAFF = "staff", "School Personnel"


class ReportMessage(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL
    )
    sender_role = models.CharField(max_length=16, choices=SenderRole.choices)
    # Snapshot so a deleted or renamed account still reads correctly in history.
    sender_name_snapshot = models.CharField(max_length=150, blank=True)
    body = models.TextField(max_length=5000)

    # Internal notes are for authorized personnel only and must never be sent to
    # the student app. The API filters on this field, not the frontend.
    is_internal = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    read_by_student_at = models.DateTimeField(null=True, blank=True)
    read_by_staff_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["report", "is_internal"])]

    def __str__(self):
        label = "internal note" if self.is_internal else "message"
        return f"{label} on report #{self.report.report_number}"


class ReportStatusHistory(models.Model):
    report = models.ForeignKey(
        Report, on_delete=models.CASCADE, related_name="status_history"
    )
    from_status = models.CharField(max_length=24, choices=ReportStatus.choices, blank=True)
    to_status = models.CharField(max_length=24, choices=ReportStatus.choices)
    changed_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL
    )
    changed_by_name = models.CharField(max_length=150, blank=True)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Report status history"

    def __str__(self):
        return f"#{self.report.report_number}: {self.from_status or '—'} → {self.to_status}"
