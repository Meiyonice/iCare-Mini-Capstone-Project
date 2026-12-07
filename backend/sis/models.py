"""
Simulated Student Information System (SIS) records.

This app stands in for the school's real SIS. Nothing here is an iCare account:
these rows are the dummy student records that iCare checks *once* during
first-time registration. Keeping them in a separate app and table means a real
SIS API integration can replace them later without touching iCare accounts.

SIS passwords are stored hashed with Django's password hashers, never in plain
text, even though the records are simulated.
"""

from django.contrib.auth.hashers import check_password, make_password
from django.db import models


class EnrollmentStatus(models.TextChoices):
    ACTIVE = "active", "Active / Currently Enrolled"
    GRADUATED = "graduated", "Graduated"
    DROPPED = "dropped", "Dropped"
    EXPELLED = "expelled", "Expelled"
    OTHER_TERMINATION = "other_termination", "Other Enrollment Termination"


class StudentRecord(models.Model):
    """One row of the simulated SIS student directory."""

    student_id = models.CharField(
        max_length=32,
        unique=True,
        help_text="School-issued student number, e.g. 2023-00145.",
    )
    full_name = models.CharField(max_length=150)
    program = models.CharField(max_length=120, blank=True)
    year_level = models.CharField(max_length=40, blank=True)
    section = models.CharField(max_length=60, blank=True)
    school_email = models.EmailField(blank=True)

    # SIS credentials — hashed, write-only in admin, never exposed by the API.
    sis_password_hash = models.CharField(max_length=128, editable=False)

    # Burned (cleared) when a registration ticket is redeemed, so a ticket can
    # only ever create one iCare account.
    registration_nonce = models.CharField(max_length=64, blank=True, editable=False)

    # Same idea for a password reset started from the login screen: verifying
    # the school password issues a short-lived ticket, and redeeming it clears
    # this nonce so the ticket cannot be used twice.
    recovery_nonce = models.CharField(max_length=64, blank=True, editable=False)

    enrollment_status = models.CharField(
        max_length=32,
        choices=EnrollmentStatus.choices,
        default=EnrollmentStatus.ACTIVE,
    )
    status_effective_date = models.DateField(
        null=True,
        blank=True,
        help_text=(
            "The official date the status took effect: graduation date for "
            "Graduated, withdrawal date for Dropped, expulsion date for "
            "Expelled, termination date otherwise. The grace period starts here."
        ),
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]
        verbose_name = "Student record (simulated SIS)"
        verbose_name_plural = "Student records (simulated SIS)"

    def __str__(self):
        return f"{self.student_id} — {self.full_name}"

    def set_sis_password(self, raw_password):
        self.sis_password_hash = make_password(raw_password)

    def check_sis_password(self, raw_password):
        return check_password(raw_password, self.sis_password_hash)

    @property
    def linked_account(self):
        """The single iCare account created from this record, if any."""
        return getattr(self, "icare_account", None)

    @property
    def is_linked(self):
        return self.linked_account is not None
