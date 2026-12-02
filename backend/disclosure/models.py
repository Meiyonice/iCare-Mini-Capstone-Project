"""
Anonymous identity disclosure.

iCare keeps anonymous reports anonymous at the application layer: the link to
the submitting account exists in the database so safeguarding staff can act on
a credible risk, but no staff surface exposes it without a recorded, two-person
decision.

This app implements that exception only. It never changes how a report is
stored, and it never reveals a reporter for a confidential report (those already
show the student to the assigned handler).
"""

from django.db import models
from django.utils import timezone


class DisclosureStatus(models.TextChoices):
    PENDING = "pending", "Pending decision"
    APPROVED = "approved", "Approved"
    DENIED = "denied", "Denied"
    REVOKED = "revoked", "Revoked"
    EXPIRED = "expired", "Expired"


class DisclosureRequest(models.Model):
    """One request to reveal the reporter behind an anonymous report."""

    report = models.ForeignKey(
        "reports.Report", on_delete=models.CASCADE, related_name="disclosure_requests"
    )
    requested_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="disclosure_requests_made",
    )
    requested_by_name = models.CharField(max_length=150, blank=True)
    requested_by_account = models.CharField(max_length=150, blank=True)
    reason = models.TextField()

    status = models.CharField(
        max_length=12, choices=DisclosureStatus.choices, default=DisclosureStatus.PENDING
    )
    decided_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="disclosure_requests_decided",
    )
    decided_by_name = models.CharField(max_length=150, blank=True)
    decided_by_account = models.CharField(max_length=150, blank=True)
    decision_note = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    # Only meaningful while approved: identity access is time limited.
    access_expires_at = models.DateTimeField(null=True, blank=True)

    revoked_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="disclosure_requests_revoked",
    )
    revoked_by_name = models.CharField(max_length=150, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Identity disclosure request"
        verbose_name_plural = "Identity disclosure requests"

    def __str__(self):
        return f"#{self.report.report_number} · {self.get_status_display()}"

    @property
    def is_active(self):
        return (
            self.status == DisclosureStatus.APPROVED
            and self.access_expires_at is not None
            and self.access_expires_at > timezone.now()
        )

    @property
    def effective_status(self):
        """Expiry is computed, never written by a background job."""
        if (
            self.status == DisclosureStatus.APPROVED
            and self.access_expires_at is not None
            and self.access_expires_at <= timezone.now()
        ):
            return DisclosureStatus.EXPIRED
        return self.status


class DisclosureAccessLog(models.Model):
    """Every time an approved identity is actually read."""

    disclosure = models.ForeignKey(
        DisclosureRequest, on_delete=models.CASCADE, related_name="access_logs"
    )
    user = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL
    )
    user_name = models.CharField(max_length=150, blank=True)
    user_account = models.CharField(max_length=150, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Identity disclosure access"
        verbose_name_plural = "Identity disclosure access log"

    def __str__(self):
        return f"{self.user_name or 'unknown'} · {self.created_at:%Y-%m-%d %H:%M}"


def access_window_hours():
    from accounts.models import SystemSettings

    return SystemSettings.load().disclosure_access_hours


def default_access_expiry():
    from datetime import timedelta

    return timezone.now() + timedelta(hours=access_window_hours())
