"""Report domain model.

A report is routed to an office when it is submitted, and the office owns it
from then on. There is no per-person assignment: each office has a handful of
personnel, and any of them may work its caseload. That removes the claim,
release and transfer machinery entirely — a case cannot be stranded by somebody
leaving, and it cannot be bounced between people.

When a case genuinely needs a second office, that office is invited explicitly
(``ReportDepartment``) and must accept before it can read the report. The owning
office stays responsible throughout.
"""

import secrets
import uuid
from pathlib import Path

from django.db import models, transaction
from django.utils import timezone

from accounts.departments import Department
from reports.validators import validate_attachment

TRACKING_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no I/O/0/1 lookalikes


def generate_tracking_code(length=10):
    chars = [secrets.choice(TRACKING_ALPHABET) for _ in range(length)]
    return "".join(chars[:5]) + "-" + "".join(chars[5:])


class Category(models.Model):
    """A report tag, and the offices it routes a report to.

    The tag list itself is defined in ``reports.catalog`` and synchronised on
    migrate. Which offices a tag belongs to is stored per tag
    (``CategoryDepartment``) and can be changed by an administrator, because a
    school's internal division of work changes more often than the tag list.
    The first office in the stored order is the one responsible for a report.
    """

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    icon = models.CharField(
        max_length=40,
        blank=True,
        help_text="Icon key used by the mobile and web apps, e.g. 'bullying'.",
    )
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name

    @property
    def departments(self):
        """Routing in stored order; the first code is the responsible office.

        A tag with no stored routing (a row created outside the sync, or a
        database that predates the routing table) falls back to the catalogue,
        so routing can never silently become empty.
        """
        cache = getattr(self, "_prefetched_objects_cache", None) or {}
        rows = cache.get("routing")
        if rows is None:
            rows = list(self.routing.all())
        codes = [row.department for row in rows]
        if codes:
            return codes
        from reports.catalog import CATEGORY_MAP

        spec = CATEGORY_MAP.get(self.slug)
        return list(spec["departments"]) if spec else []


class CategoryDepartment(models.Model):
    """One office that a tag routes a report to.

    ``position`` keeps the order the administrator set: the first office owns
    the report and the rest join as coordinating offices. Changing this table
    affects reports submitted afterwards; an existing report keeps the offices
    it was routed to, so history is never rewritten.
    """

    category = models.ForeignKey(
        Category, on_delete=models.CASCADE, related_name="routing"
    )
    department = models.CharField(max_length=24, choices=Department.choices)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["category", "department"],
                name="unique_category_department",
            )
        ]
        verbose_name = "Category office"
        verbose_name_plural = "Category offices"

    def __str__(self):
        return f"{self.category.slug} → {self.department}"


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

OPEN_STATUSES = [
    ReportStatus.SUBMITTED,
    ReportStatus.UNDER_REVIEW,
    ReportStatus.IN_PROGRESS,
    ReportStatus.AWAITING_INFO,
]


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

    report_type = models.CharField(max_length=20, choices=ReportType.choices)
    # A report may concern more than one thing; every selected tag contributes
    # its offices to the routing.
    categories = models.ManyToManyField(
        Category, related_name="reports", help_text="Tags chosen by the student."
    )

    title = models.CharField(max_length=160)
    description = models.TextField(max_length=5000)
    status = models.CharField(
        max_length=24, choices=ReportStatus.choices, default=ReportStatus.SUBMITTED
    )
    priority = models.CharField(
        max_length=10, choices=Priority.choices, default=Priority.NORMAL, db_index=True
    )

    # The office responsible for the case. Set from the tags at submission and
    # never changed afterwards: coordination adds offices, it does not move
    # responsibility.
    owning_department = models.CharField(
        max_length=24,
        choices=Department.choices,
        db_index=True,
        help_text="The office responsible for this report.",
    )
    # Routing rule: any concern involving school personnel is a Dean's Office
    # case. The student reports it without naming anybody.
    staff_involved = models.BooleanField(
        default=False,
        help_text="The concern involves a member of school personnel.",
    )

    # Always stored, so the submitting student can see the report in My Reports
    # and hold a conversation. Staff-facing serializers never include it for
    # anonymous reports — see reports/serializers.py.
    submitted_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="reports_submitted"
    )

    # A follow-up is a new report that points at the earlier one. The parent is
    # never reopened or edited, so both conversations stay readable and the
    # office can see the whole history.
    related_report = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="follow_ups",
        help_text="The earlier report this one follows up on, if any.",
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
            models.Index(fields=["owning_department", "status"]),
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

    @property
    def is_closed(self):
        return self.status in CLOSED_REPORT_STATUSES

    @property
    def owning_department_label(self):
        return dict(Department.choices).get(self.owning_department, self.owning_department)

    @property
    def category_names(self):
        return [category.name for category in self.categories.all()]

    def touch(self):
        self.last_activity_at = timezone.now()
        self.save(update_fields=["last_activity_at", "updated_at"])

    # --- departments -------------------------------------------------------
    def active_department_codes(self):
        return [
            row.department
            for row in self.involvements.all()
            if row.status == InvolvementStatus.ACTIVE
        ]

    def has_department(self, code):
        if not code:
            return False
        return self.involvements.filter(
            department=code, status=InvolvementStatus.ACTIVE
        ).exists()


class InvolvementStatus(models.TextChoices):
    ACTIVE = "active", "Involved"
    PENDING = "pending", "Awaiting acceptance"
    DECLINED = "declined", "Declined"


class DepartmentRole(models.TextChoices):
    OWNER = "owner", "Lead office"
    COORDINATING = "coordinating", "Coordinating office"


class ReportDepartment(models.Model):
    """One office's involvement in one report.

    A row exists from the moment the report is routed (status ``active``) or from
    the moment another office asks for help (status ``pending``). Only an
    ``active`` row grants access, so an invited office cannot read the report
    until it accepts — and a declined invitation grants nothing at all.
    """

    report = models.ForeignKey(
        Report, on_delete=models.CASCADE, related_name="involvements"
    )
    department = models.CharField(max_length=24, choices=Department.choices, db_index=True)
    role = models.CharField(
        max_length=16, choices=DepartmentRole.choices, default=DepartmentRole.COORDINATING
    )
    status = models.CharField(
        max_length=12,
        choices=InvolvementStatus.choices,
        default=InvolvementStatus.ACTIVE,
        db_index=True,
    )

    # Who asked for this office and why. Empty for the offices the routing chose
    # at submission, which nobody requested.
    requested_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="coordination_requests_sent",
    )
    reason = models.CharField(max_length=255, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="coordination_requests_decided",
    )
    decision_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "Report department"
        verbose_name_plural = "Report departments"
        constraints = [
            # One open involvement per office per report: no duplicate requests,
            # and an accepted office cannot be invited again.
            models.UniqueConstraint(
                fields=["report", "department"],
                condition=models.Q(status__in=["active", "pending"]),
                name="unique_open_department_per_report",
            )
        ]

    def __str__(self):
        return f"#{self.report.report_number} · {self.department} ({self.status})"

    @property
    def department_label(self):
        return dict(Department.choices).get(self.department, self.department)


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
    # The office the staff member replied from, so a coordinated thread still
    # reads correctly ("Guidance Office") without exposing the person.
    sender_department = models.CharField(
        max_length=24, choices=Department.choices, blank=True
    )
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
