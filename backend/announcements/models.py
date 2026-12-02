"""
Administrator announcements.

One announcement is written once and delivered as an ordinary in-app
notification to the accounts in its audience. The audience is resolved from
each account's role on the server, never from a list sent by the browser, and
reading an announcement is checked against the same rule.

An announcement may target more than one group at once (for example students
and staff, or everyone). The selected groups are stored as a small
comma-separated list of keys: the set of groups is fixed, and this keeps
audience filtering working on both the SQLite development database and
PostgreSQL without a JSON lookup.
"""

from django.db import models
from django.utils import timezone

from accounts.models import Role


class Audience(models.TextChoices):
    STUDENTS = "students", "Students"
    STAFF = "staff", "Staff"
    COORDINATORS = "coordinators", "Coordinators"
    ADMINISTRATORS = "administrators", "Administrators"


# Stable display and storage order. Keep this in step with Audience above.
AUDIENCE_ORDER = tuple(Audience.values)
ALL_AUDIENCES = AUDIENCE_ORDER

# The roles each audience covers. "Staff" means the staff role specifically;
# coordinators and administrators are separate groups (and everyone means all
# four groups together).
AUDIENCE_ROLES = {
    Audience.STUDENTS: (Role.STUDENT,),
    Audience.STAFF: (Role.PERSONNEL,),
    Audience.COORDINATORS: (Role.COORDINATOR,),
    Audience.ADMINISTRATORS: (Role.ADMIN,),
}


def parse_audiences(value):
    """Return audience keys from the stored comma-separated list."""
    if not value:
        return []
    selected = {part.strip() for part in value.split(",") if part.strip()}
    return [audience for audience in AUDIENCE_ORDER if audience in selected]


def serialize_audiences(values):
    """Store audience keys in a stable order, ignoring duplicates."""
    selected = {value for value in values if value in AUDIENCE_ROLES}
    return ",".join(audience for audience in AUDIENCE_ORDER if audience in selected)


class Kind(models.TextChoices):
    NOTICE = "notice", "Announcement"
    MAINTENANCE = "maintenance", "Maintenance notice"


class Announcement(models.Model):
    title = models.CharField(max_length=160)
    body = models.TextField()
    audiences = models.CharField(
        max_length=100,
        default=",".join(ALL_AUDIENCES),
        help_text="Comma-separated audience keys, for example students,staff.",
    )
    kind = models.CharField(
        max_length=20, choices=Kind.choices, default=Kind.NOTICE
    )

    # Maintenance details are optional and always shown as estimates.
    maintenance_start = models.DateTimeField(null=True, blank=True)
    maintenance_expected_end = models.DateTimeField(null=True, blank=True)
    affected_services = models.CharField(max_length=200, blank=True)

    created_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="announcements",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # A draft has no published_at. Once published the timestamp is the record of
    # when recipients were notified and is never rewritten.
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    archived_at = models.DateTimeField(null=True, blank=True, db_index=True)
    # Revoking withdraws a notice: recipients stop seeing it and their
    # notifications are removed, while administrators keep the record.
    revoked_at = models.DateTimeField(null=True, blank=True, db_index=True)
    revoked_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="revoked_announcements",
    )

    class Meta:
        ordering = ["-published_at", "-created_at"]
        verbose_name = "Announcement"
        verbose_name_plural = "Announcements"

    def __str__(self):
        return self.title

    @property
    def is_published(self):
        return self.published_at is not None

    @property
    def is_archived(self):
        return self.archived_at is not None

    @property
    def is_revoked(self):
        return self.revoked_at is not None

    @property
    def updated_after_publish(self):
        return bool(
            self.published_at and self.updated_at and self.updated_at > self.published_at
        )

    @property
    def audience_list(self):
        return parse_audiences(self.audiences)

    @property
    def audience_label(self):
        keys = self.audience_list
        if not keys or len(keys) == len(ALL_AUDIENCES):
            return "All users"
        labels = [Audience(key).label for key in keys]
        if len(labels) == 1:
            return f"{labels[0]} only"
        # Sentence case: "Students and staff", "Students, staff and coordinators".
        lowered = [labels[0]] + [label.lower() for label in labels[1:]]
        return f"{', '.join(lowered[:-1])} and {lowered[-1]}"

    @property
    def roles(self):
        roles = set()
        for audience in self.audience_list:
            roles.update(AUDIENCE_ROLES.get(audience, ()))
        return tuple(roles)

    def recipients(self):
        """Every active account in the selected audiences."""
        from accounts.models import User

        return User.objects.filter(
            role__in=self.roles, is_active=True, deleted_at__isnull=True
        )

    def is_visible_to(self, user):
        if not getattr(user, "is_authenticated", False):
            return False
        if user.role == Role.ADMIN:
            return True
        if not self.is_published or self.is_revoked:
            return False
        return user.role in self.roles

    def mark_published(self):
        if self.published_at is None:
            self.published_at = timezone.now()
            self.save(update_fields=["published_at", "updated_at"])
        return self.published_at

    def mark_revoked(self, actor=None):
        if self.revoked_at is None:
            self.revoked_at = timezone.now()
            self.revoked_by = actor
            self.save(update_fields=["revoked_at", "revoked_by", "updated_at"])
        return self.revoked_at
