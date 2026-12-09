"""
Audit trail.

Any action that touches sensitive data — viewing a confidential report, changing
a status, routing a report to an office, managing accounts, changing settings —
is written here so the school can answer "who saw what, and when".
"""

from django.db import models


class AuditCategory(models.TextChoices):
    SECURITY = "security", "Security / authentication"
    ACCOUNT = "account", "Account management"
    REPORT = "report", "Report activity"
    SYSTEM = "system", "System configuration"


class AuditLog(models.Model):
    actor = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="audit_entries",
    )
    # Snapshot: deleting or renaming an account must not erase who did what.
    actor_name = models.CharField(max_length=150, blank=True)
    category = models.CharField(
        max_length=20, choices=AuditCategory.choices, default=AuditCategory.SYSTEM,
        db_index=True,
    )
    action = models.CharField(max_length=80, db_index=True)
    target_type = models.CharField(max_length=60, blank=True)
    target_id = models.CharField(max_length=40, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Audit log entry"
        verbose_name_plural = "Audit log"

    def __str__(self):
        return f"{self.action} by {self.actor_id or 'anonymous'}"
