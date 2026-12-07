"""What each role may do.

iCare has three roles and the capabilities are part of the code, not data:

* **Student** — submits reports and talks to the office handling them.
* **Department Personnel** — works the reports routed to their own office and
  takes part in coordination.
* **Administrator** — accounts, oversight of every office, configuration and
  the audit trail.

There is no permission table and no administrator screen that can change this
matrix. A capability is added by editing this file and the view that enforces
it, which keeps the rules reviewable in a diff instead of a database row.

Report-level access is a separate question and is never answered here: see
``reports.permissions``. A capability says a role *may* do something; the report
scope says *which* reports it may do it to.
"""

from accounts.departments import Department  # noqa: F401  (re-exported convenience)
from accounts.models import Role


def _personnel():
    return frozenset(
        {
            # Their own department's caseload.
            "reports.view",
            "reports.view_details",
            "reports.update_status",
            "reports.reply",
            "reports.add_notes",
            "reports.upload_attachments",
            "reports.escalate",
            # Department coordination.
            "reports.request_coordination",
            "reports.decide_coordination",
            # Read-only workspace.
            "dashboard.view",
        }
    )


def _administrator():
    return _personnel() | frozenset(
        {
            # Every office's reports, and oversight of the whole caseload.
            "reports.view_all",
            "oversight.monitor",
            # Accounts, people and access.
            "users.view",
            "users.manage",
            "users.reset_password",
            "users.delete",
            # School-wide configuration and records.
            "settings.manage",
            "announcements.manage",
            "system.metrics",
            "audit.view",
        }
    )


ROLE_CAPABILITIES = {
    Role.STUDENT: frozenset(),
    Role.PERSONNEL: _personnel(),
    Role.ADMIN: _administrator(),
}

# Codenames that exist, for documentation and for a readable refusal message.
ALL_CODENAMES = frozenset().union(*ROLE_CAPABILITIES.values())


def codenames_for(user):
    """Effective capabilities for one signed-in account."""
    if not getattr(user, "is_authenticated", False):
        return frozenset()
    return ROLE_CAPABILITIES.get(getattr(user, "role", None), frozenset())


def has_permission(user, codename):
    """Backend source of truth. A frontend check is never the gate."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if not getattr(user, "is_active", False) or getattr(user, "is_deleted", False):
        return False
    return codename in codenames_for(user)
