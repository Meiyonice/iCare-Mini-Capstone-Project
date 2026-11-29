"""
iCare accounts and student access.

There are two separate identities in this system and they must not be confused:

* the simulated SIS record (sis.StudentRecord) — the school's student directory,
  used once, at registration;
* the iCare account (User, below) — what the student signs in with from then on.

iCare links the two with a OneToOne field, which also guarantees a student ID can
only ever be registered once.
"""

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class Role(models.TextChoices):
    STUDENT = "student", "Student"
    PERSONNEL = "personnel", "School Personnel"
    ADMIN = "admin", "Administrator"


class AccessState(models.TextChoices):
    ACTIVE = "active", "Active"
    GRACE = "grace", "In grace period"
    EXPIRED = "expired", "Access expired"
    DISABLED = "disabled", "Disabled by administrator"


class User(AbstractUser):
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    full_name = models.CharField(max_length=150, blank=True)

    # Students only: the verified SIS record this account was created from.
    student_record = models.OneToOneField(
        "sis.StudentRecord",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="icare_account",
        help_text="Verified SIS record (students only). Never exposed to personnel.",
    )

    # Personnel only.
    department = models.CharField(max_length=120, blank=True)
    position = models.CharField(max_length=120, blank=True)

    # Students only: computed from enrollment status + configured grace period.
    access_expires_at = models.DateTimeField(null=True, blank=True)
    access_disabled_at = models.DateTimeField(
        null=True, blank=True, help_text="Set by the system when the grace period ends."
    )

    must_change_password = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.display_name} ({self.get_role_display()})"

    @property
    def display_name(self):
        return self.full_name or self.get_full_name() or self.username

    @property
    def is_student(self):
        return self.role == Role.STUDENT

    @property
    def access_state(self):
        if not self.is_active:
            return AccessState.DISABLED
        if self.access_expires_at is None:
            return AccessState.ACTIVE
        if self.access_expires_at > timezone.now():
            return AccessState.GRACE
        return AccessState.EXPIRED

    def has_active_access(self, at=None):
        """Backend source of truth for 'may this account use iCare right now?'."""
        if not self.is_active:
            return False
        if not self.is_student:
            return True
        if self.access_disabled_at is not None:
            return False
        if self.access_expires_at is None:
            return True
        return self.access_expires_at > (at or timezone.now())


def default_notify_offsets():
    return [30, 7]


class SystemSettings(models.Model):
    """Single row of administrator-tunable settings."""

    grace_days_graduated = models.PositiveSmallIntegerField(default=30)
    grace_days_dropped = models.PositiveSmallIntegerField(default=7)
    grace_days_expelled = models.PositiveSmallIntegerField(default=7)
    grace_days_other_termination = models.PositiveSmallIntegerField(default=7)

    notify_days_before = models.JSONField(
        default=default_notify_offsets,
        help_text="Days before expiry at which students are notified, e.g. [30, 7].",
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "System settings"
        verbose_name_plural = "System settings"

    def __str__(self):
        return "System settings"

    def save(self, *args, **kwargs):
        self.pk = 1  # enforce a singleton row
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Notification(models.Model):
    """In-app notifications shown in the student app (and staff bell)."""

    class Kind(models.TextChoices):
        ACCESS_EXPIRING = "access_expiring", "Access expiring soon"
        ACCESS_EXPIRED = "access_expired", "Access expired"
        REPORT_UPDATE = "report_update", "Report update"
        NEW_MESSAGE = "new_message", "New message"
        SYSTEM = "system", "System announcement"

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="notifications"
    )
    kind = models.CharField(max_length=32, choices=Kind.choices, default=Kind.SYSTEM)
    title = models.CharField(max_length=160)
    body = models.TextField(blank=True)
    report = models.ForeignKey(
        "reports.Report",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="notifications",
    )

    # Prevents the daily job from sending the same reminder twice.
    dedupe_key = models.CharField(
        max_length=140, unique=True, null=True, blank=True, editable=False
    )

    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at"])]

    def __str__(self):
        return f"{self.get_kind_display()} → {self.user_id}"

    @property
    def is_read(self):
        return self.read_at is not None
