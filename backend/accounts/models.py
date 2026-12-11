"""
iCare accounts and student access.

There are two separate identities in this system and they must not be confused:

* the simulated SIS record (sis.StudentRecord) — the school's student directory,
  used once, at registration;
* the iCare account (User, below) — what the student signs in with from then on.

iCare links the two with a OneToOne field, which also guarantees a student ID can
only ever be registered once.
"""

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models import Q
from django.utils import timezone
from pathlib import Path
import uuid

from accounts.departments import Department


def avatar_upload_path(instance, filename):
    suffix = Path(filename).suffix.lower() or ".jpg"
    return f"avatars/{instance.pk or 'new'}/{uuid.uuid4().hex}{suffix}"


class UserManager(BaseUserManager):
    """
    Accounts sign in with an Account ID only, so there is no email parameter.

    Django's stock manager always passes ``email`` to the model, which no longer
    exists here; this manager keeps ``create_user``/``create_superuser`` working
    (including ``createsuperuser`` and the test helpers).
    """

    use_in_migrations = True

    def _create_user(self, username, password, **extra_fields):
        if not username:
            raise ValueError("An Account ID is required.")
        user = self.model(username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, username, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(username, password, **extra_fields)

    def create_superuser(self, username, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(username, password, **extra_fields)


class Role(models.TextChoices):
    STUDENT = "student", "Student"
    PERSONNEL = "personnel", "Department Personnel"
    ADMIN = "admin", "Administrator"


# Roles that belong to the staff-facing dashboard. Every office is staffed by
# personnel; the administrator oversees all of them.
STAFF_ROLES = (Role.PERSONNEL, Role.ADMIN)


class ThemePreference(models.TextChoices):
    """Per-account appearance choice. Never a system-wide setting."""

    LIGHT = "light", "Light"
    DARK = "dark", "Dark"
    SYSTEM = "system", "System"


class AccessState(models.TextChoices):
    ACTIVE = "active", "Active"
    GRACE = "grace", "In grace period"
    EXPIRED = "expired", "Access expired"
    DISABLED = "disabled", "Disabled by administrator"


class User(AbstractUser):
    # iCare identifies people by Account ID; email is not collected or stored.
    email = None

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    full_name = models.CharField(max_length=150, blank=True)

    objects = UserManager()

    # `createsuperuser` should ask for an Account ID and password only.
    REQUIRED_FIELDS = []

    # Students only: the verified SIS record this account was created from.
    student_record = models.OneToOneField(
        "sis.StudentRecord",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="icare_account",
        help_text="Verified SIS record (students only). Never exposed to personnel.",
    )

    # Personnel only: the office they work in. A report is routed to an office,
    # not to a person, so this is what decides which caseload they can open.
    department = models.CharField(
        max_length=24,
        choices=Department.choices,
        blank=True,
        db_index=True,
        help_text="The office this account belongs to (personnel only).",
    )
    position = models.CharField(max_length=120, blank=True)

    # Students only: computed from enrollment status + configured grace period.
    access_expires_at = models.DateTimeField(null=True, blank=True)
    access_disabled_at = models.DateTimeField(
        null=True, blank=True, help_text="Set by the system when the grace period ends."
    )

    must_change_password = models.BooleanField(default=False)

    # Which version of the password policy this account's current password was
    # set under. An older number means the policy changed after the last change;
    # the account is then asked to set a new password at its next sign-in. The
    # stored hash itself is never read or rewritten by that upgrade.
    password_policy_version = models.PositiveSmallIntegerField(default=0)

    avatar = models.ImageField(
        upload_to=avatar_upload_path,
        null=True,
        blank=True,
        help_text="Profile picture, cropped square and resized by the server.",
    )

    # Ordinary contact details: the account holder may change these at once.
    # Account ID remains the sign-in identifier, so this is contact information
    # only; nothing in iCare delivers mail unless a mail backend is configured.
    contact_email = models.EmailField(
        blank=True,
        default="",
        help_text="Contact email (institutional preferred). Optional.",
    )
    # A contact email is only trusted for password recovery after the account
    # holder proves they can read it. A value typed by an administrator is never
    # marked verified here.
    contact_email_verified_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the account holder confirmed this address. Recovery needs it.",
    )

    # A requested replacement address. It stays separate from contact_email so
    # the previous, verified address remains the recovery destination until the
    # new one is confirmed.
    pending_email = models.EmailField(blank=True, default="")
    pending_email_token_hash = models.CharField(max_length=64, blank=True, default="")
    pending_email_expires_at = models.DateTimeField(null=True, blank=True)

    contact_number = models.CharField(
        max_length=32,
        blank=True,
        default="",
        help_text="Mobile or landline contact number. Optional.",
    )

    # Per-account appearance, chosen in Account → Personalization.
    theme_preference = models.CharField(
        max_length=10,
        choices=ThemePreference.choices,
        default=ThemePreference.SYSTEM,
    )

    # Soft deletion: the row and every report, message and audit record stay in
    # place; only sign-in is blocked. This keeps history readable without
    # resurrecting a deleted identity.
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    deleted_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deleted_accounts",
    )
    deletion_reason = models.CharField(max_length=255, blank=True)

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
    def department_label(self):
        return self.get_department_display() if self.department else ""

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    @property
    def has_verified_email(self):
        """Whether a recovery email has been proven to belong to this account."""
        return bool(self.contact_email and self.contact_email_verified_at)

    @property
    def access_state(self):
        if self.is_deleted:
            return AccessState.DISABLED
        if not self.is_active:
            return AccessState.DISABLED
        if self.access_expires_at is None:
            return AccessState.ACTIVE
        if self.access_expires_at > timezone.now():
            return AccessState.GRACE
        return AccessState.EXPIRED

    def has_active_access(self, at=None):
        """Backend source of truth for 'may this account use iCare right now?'."""
        if self.is_deleted or not self.is_active:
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

    # Handling targets. They are shown as "overdue" on the dashboard and never
    # change a report's priority automatically.
    acknowledge_within_hours = models.PositiveSmallIntegerField(
        default=24, help_text="Target for a first response to a new report."
    )
    followup_within_hours = models.PositiveSmallIntegerField(
        default=72, help_text="Target for activity on a case that is still open."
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
        NEW_REPORT = "new_report", "New report for your office"
        COORDINATION_REQUESTED = "coordination_requested", "Coordination requested"
        COORDINATION_ACCEPTED = "coordination_accepted", "Coordination accepted"
        COORDINATION_DECLINED = "coordination_declined", "Coordination declined"
        NEW_MESSAGE = "new_message", "New message"
        SECURITY_ALERT = "security_alert", "Security alert"
        SYSTEM = "system", "System announcement"
        ANNOUNCEMENT = "announcement", "Announcement"
        MAINTENANCE = "maintenance", "Maintenance notice"
        REPORT_OVERDUE = "report_overdue", "Report overdue"
        CRITICAL_ESCALATION = "critical_escalation", "Critical escalation"
        STAFF_ACTIVATED = "staff_activated", "Invited staff account activated"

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

    # Announcement this notification belongs to, if any. Stored as a plain id
    # (announcements are archived, never deleted) so the two apps do not need a
    # circular migration.
    announcement_id = models.PositiveIntegerField(null=True, blank=True, db_index=True)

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


class ProfileChangeRequest(models.Model):
    """
    A request to change official institutional information.

    Ordinary details (contact email, phone, picture, password) are edited
    directly. Official details (name, department, position) are only applied
    after another administrator approves the request, so the record keeps who
    asked, what it said before, why, and who decided.
    """

    class Field(models.TextChoices):
        FULL_NAME = "full_name", "Full name"
        DEPARTMENT = "department", "Department"
        POSITION = "position", "Position"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="profile_change_requests"
    )
    field = models.CharField(max_length=20, choices=Field.choices)
    current_value = models.TextField(blank=True)
    requested_value = models.TextField()
    reason = models.TextField(blank=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="decided_profile_change_requests",
    )
    decision_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Profile change request"
        verbose_name_plural = "Profile change requests"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "field"],
                condition=Q(status="pending"),
                name="unique_pending_profile_change",
            )
        ]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"{self.get_field_display()} → {self.user_id} ({self.status})"

    @property
    def field_label(self):
        return self.get_field_display()


class PasswordRecoveryToken(models.Model):
    """
    A single-use staff/administrator password-recovery token.

    Only the SHA-256 of the token is stored, so a database read cannot be turned
    into a working reset link. The raw token exists only in the email that is
    sent to the registered, verified address.
    """

    user = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        related_name="password_recovery_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    requested_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "used_at"])]

    def __str__(self):
        return f"Recovery token for {self.user_id} ({'used' if self.used_at else 'open'})"

    @property
    def is_usable(self):
        return self.used_at is None and self.expires_at > timezone.now()


class StaffInvitation(models.Model):
    """
    An invitation for a newly created staff account to choose its own password.

    Only the SHA-256 of the token is stored, so a database read cannot be turned
    into a working invitation. The raw token exists only in the email sent to
    the address the administrator entered. A resend revokes the earlier row and
    creates a new one, so a pending account never has two usable invitations.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting activation"
        EXPIRED = "expired", "Expired"
        USED = "used", "Activated"
        REVOKED = "revoked", "Cancelled"

    user = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        related_name="staff_invitations",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sent_staff_invitations",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    # Set only when the mail backend accepted the message. An invitation whose
    # address never received anything is not reported as sent.
    sent_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "used_at"])]

    def __str__(self):
        return f"Invitation for {self.user_id} ({self.status})"

    @property
    def status(self):
        if self.used_at is not None:
            return self.Status.USED
        if self.revoked_at is not None:
            return self.Status.REVOKED
        if self.expires_at <= timezone.now():
            return self.Status.EXPIRED
        return self.Status.PENDING

    @property
    def is_usable(self):
        return self.status == self.Status.PENDING


class PushDevice(models.Model):
    """One phone that wants an alert when something happens in iCare.

    The token is the Expo push token for the installation. Two rules keep it
    safe on a shared classroom phone:

    * it is bound to the account that registered it, and the next account to
      sign in on the same phone takes it over (the token is unique);
    * the phone is unbound when the person signs out.

    Nothing in the table is personal data: a push token cannot be read back as
    a message, and the message itself is always the same general sentence (see
    accounts/push.py).
    """

    class Platform(models.TextChoices):
        ANDROID = "android", "Android"
        IOS = "ios", "iOS"

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="push_devices"
    )
    token = models.CharField(max_length=200, unique=True)
    platform = models.CharField(
        max_length=16, choices=Platform.choices, default=Platform.ANDROID
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["user"])]

    def __str__(self):
        return f"{self.platform} push device of {self.user_id}"
