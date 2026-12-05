"""Central role-permission configuration.

A role says *who* someone is; a permission says what that role may do. Roles
stay coarse (Student, Staff, Coordinator, Administrator) and every capability an
administrator can switch on or off is listed once, here.

The registry is code: codenames, labels, descriptions and safe defaults. The
switches are data: ``accounts.RolePermission`` rows hold an administrator's
decision, and a missing row means "use the default". A new permission therefore
ships with a sensible default instead of silently locking everyone out.

Report-level exclusions are a separate system and always win: see
``reports.permissions.is_excluded``. Nothing in this file grants access to a
report from which a person was explicitly excluded.
"""

from django.core.exceptions import ValidationError

from accounts.models import RolePermission

# --- Categories -------------------------------------------------------------
USER_MANAGEMENT = "User Management"
REPORTS = "Reports"
INVESTIGATION = "Investigation"
OVERSIGHT = "Coordinator Oversight"
DASHBOARD = "Dashboards and Analytics"
NOTIFICATIONS = "Notifications"
SYSTEM = "System Administration"

CATEGORY_ORDER = [
    USER_MANAGEMENT,
    REPORTS,
    INVESTIGATION,
    OVERSIGHT,
    DASHBOARD,
    NOTIFICATIONS,
    SYSTEM,
]

ALL_STAFF = ("personnel", "coordinator", "admin")
OVERSIGHT_ROLES = ("coordinator", "admin")
ADMIN_ONLY = ("admin",)

# Codename -> definition. Order inside the file is the order the matrix shows.
PERMISSIONS = {
    # --- User Management ----------------------------------------------------
    "users.view": {
        "category": USER_MANAGEMENT,
        "label": "View users",
        "description": "Open the account directory and staff profiles.",
        "roles": ("coordinator", "admin"),
    },
    "users.create": {
        "category": USER_MANAGEMENT,
        "label": "Create users",
        "description": "Add staff, coordinator or administrator accounts.",
        "roles": ADMIN_ONLY,
    },
    "users.edit": {
        "category": USER_MANAGEMENT,
        "label": "Edit users",
        "description": "Change names, departments and positions.",
        "roles": ADMIN_ONLY,
    },
    "users.disable": {
        "category": USER_MANAGEMENT,
        "label": "Disable accounts",
        "description": "Block sign-in without deleting history.",
        "roles": ADMIN_ONLY,
    },
    "users.reactivate": {
        "category": USER_MANAGEMENT,
        "label": "Reactivate accounts",
        "description": "Restore sign-in for a disabled account.",
        "roles": ADMIN_ONLY,
    },
    "users.manage_roles": {
        "category": USER_MANAGEMENT,
        "label": "Manage roles",
        "description": "Change which role an account belongs to.",
        "roles": ADMIN_ONLY,
    },
    # --- Reports ------------------------------------------------------------
    "reports.view_unassigned": {
        "category": REPORTS,
        "label": "View unassigned reports",
        "description": "See the shared pool of reports nobody has claimed yet.",
        "roles": ALL_STAFF,
    },
    "reports.claim": {
        "category": REPORTS,
        "label": "Claim reports",
        "description": "Take a report from the pool and become its handler.",
        "roles": ALL_STAFF,
    },
    "reports.view_assigned": {
        "category": REPORTS,
        "label": "View assigned reports",
        "description": "See your own caseload and its conversations.",
        "roles": ALL_STAFF,
    },
    "reports.release": {
        "category": REPORTS,
        "label": "Release reports",
        "description": "Return a report you hold to the unassigned pool.",
        "roles": ALL_STAFF,
    },
    "reports.request_transfer": {
        "category": REPORTS,
        "label": "Request transfers",
        "description": "Ask another eligible person to take over a report.",
        "roles": ALL_STAFF,
    },
    "reports.accept_transfer": {
        "category": REPORTS,
        "label": "Accept transfers",
        "description": "Accept a transfer request addressed to you.",
        "roles": ALL_STAFF,
    },
    "reports.decline_transfer": {
        "category": REPORTS,
        "label": "Decline transfers",
        "description": "Decline a transfer request addressed to you.",
        "roles": ALL_STAFF,
    },
    "reports.view_assignment_history": {
        "category": REPORTS,
        "label": "View assignment history",
        "description": "Read every claim, release, transfer and reassignment.",
        "roles": ALL_STAFF,
    },
    "reports.view_details": {
        "category": REPORTS,
        "label": "View report details",
        "description": "Open a report's description, evidence and conversation.",
        "roles": ALL_STAFF,
    },
    # --- Investigation ------------------------------------------------------
    "investigation.update_status": {
        "category": INVESTIGATION,
        "label": "Update investigation status",
        "description": "Move a report through Submitted → Resolved / Closed.",
        "roles": ALL_STAFF,
    },
    "investigation.add_notes": {
        "category": INVESTIGATION,
        "label": "Add internal notes",
        "description": "Write staff-only notes that students never see.",
        "roles": ALL_STAFF,
    },
    "investigation.send_messages": {
        "category": INVESTIGATION,
        "label": "Send permitted messages",
        "description": "Reply to the reporter in the report conversation.",
        "roles": ALL_STAFF,
    },
    "investigation.upload_attachments": {
        "category": INVESTIGATION,
        "label": "Upload attachments",
        "description": "Attach evidence to a report you handle.",
        "roles": ALL_STAFF,
    },
    "investigation.view_history": {
        "category": INVESTIGATION,
        "label": "View investigation history",
        "description": "Read the status, priority and assignment timeline.",
        "roles": ALL_STAFF,
    },
    "investigation.escalate": {
        "category": INVESTIGATION,
        "label": "Escalate reports",
        "description": "Raise priority or escalate a case to oversight.",
        "roles": OVERSIGHT_ROLES,
    },
    # --- Coordinator Oversight ---------------------------------------------
    "oversight.view_workload": {
        "category": OVERSIGHT,
        "label": "View staff workload",
        "description": "See how many open cases each person is holding.",
        "roles": OVERSIGHT_ROLES,
    },
    "oversight.monitor_assignments": {
        "category": OVERSIGHT,
        "label": "Monitor assignments",
        "description": "See the whole caseload across staff and coordinators.",
        "roles": OVERSIGHT_ROLES,
    },
    "oversight.view_pending_transfers": {
        "category": OVERSIGHT,
        "label": "View pending transfers",
        "description": "Monitor transfer requests that are awaiting an answer.",
        "roles": OVERSIGHT_ROLES,
    },
    "oversight.view_overdue": {
        "category": OVERSIGHT,
        "label": "View overdue reports",
        "description": "See cases past the acknowledgement or follow-up target.",
        "roles": OVERSIGHT_ROLES,
    },
    "oversight.request_updates": {
        "category": OVERSIGHT,
        "label": "Request staff updates",
        "description": "Ask a handler for a progress update on a case.",
        "roles": OVERSIGHT_ROLES,
    },
    "oversight.reassign": {
        "category": OVERSIGHT,
        "label": "Perform authorized reassignment",
        "description": "Move a report to another handler, with a reason.",
        "roles": OVERSIGHT_ROLES,
    },
    "oversight.view_operational_stats": {
        "category": OVERSIGHT,
        "label": "View operational statistics",
        "description": "Read assignment, transfer and timeliness totals.",
        "roles": OVERSIGHT_ROLES,
    },
    # --- Dashboards ---------------------------------------------------------
    "dashboard.view": {
        "category": DASHBOARD,
        "label": "View dashboards",
        "description": "Open the staff dashboard shell.",
        "roles": ALL_STAFF,
    },
    "dashboard.view_report_stats": {
        "category": DASHBOARD,
        "label": "View report statistics",
        "description": "See counts by status, type, category and priority.",
        "roles": ALL_STAFF,
    },
    "dashboard.view_workload_stats": {
        "category": DASHBOARD,
        "label": "View workload statistics",
        "description": "See how work is distributed across personnel.",
        "roles": OVERSIGHT_ROLES,
    },
    "dashboard.export_reports": {
        "category": DASHBOARD,
        "label": "Export permitted reports",
        "description": "Download report data within the exporter's own scope.",
        "roles": OVERSIGHT_ROLES,
    },
    "dashboard.view_analytics": {
        "category": DASHBOARD,
        "label": "View operational analytics",
        "description": "See trend and timeliness analytics.",
        "roles": OVERSIGHT_ROLES,
    },
    # --- Notifications ------------------------------------------------------
    "notifications.assignment": {
        "category": NOTIFICATIONS,
        "label": "Receive assignment notifications",
        "description": "Be told about new pool reports and claims you made.",
        "roles": ALL_STAFF,
    },
    "notifications.transfer": {
        "category": NOTIFICATIONS,
        "label": "Receive transfer notifications",
        "description": "Be told when a transfer is requested, accepted or declined.",
        "roles": ALL_STAFF,
    },
    "notifications.oversight": {
        "category": NOTIFICATIONS,
        "label": "Receive oversight notifications",
        "description": "Be told about overdue cases and reports needing intervention.",
        "roles": OVERSIGHT_ROLES,
    },
    "notifications.manage_preferences": {
        "category": NOTIFICATIONS,
        "label": "Manage notification preferences",
        "description": "Choose which notification kinds are delivered.",
        "roles": ALL_STAFF,
    },
    # --- System -------------------------------------------------------------
    "system.manage_permissions": {
        "category": SYSTEM,
        "label": "Manage role permissions",
        "description": "Change this matrix. Removing it from every role locks it.",
        "roles": ADMIN_ONLY,
    },
    "system.manage_config": {
        "category": SYSTEM,
        "label": "Manage system configuration",
        "description": "Change grace periods, targets and categories.",
        "roles": ADMIN_ONLY,
    },
    "system.view_audit": {
        "category": SYSTEM,
        "label": "View permitted audit logs",
        "description": "Read the audit trail allowed for the viewer's role.",
        "roles": OVERSIGHT_ROLES,
    },
}

PERMISSION_CODES = tuple(PERMISSIONS)


class PermissionLockout(ValidationError):
    """Raised when a change would remove the last way to manage permissions."""


def invalidate_cache(user=None):
    """Drop a memoized permission set held on one account instance."""
    if user is not None and hasattr(user, "_icare_permissions"):
        delattr(user, "_icare_permissions")


def default_codenames(role):
    return {code for code, spec in PERMISSIONS.items() if role in spec["roles"]}


def role_codenames(role):
    """Effective permission set for a role: defaults plus stored overrides.

    Deliberately not cached at module level: a module cache outlives a rolled
    back transaction, which would enforce a permission change that never
    committed. Per-account caching (below) keeps a request cheap without that
    risk, because the account object is rebuilt for every request.
    """
    effective = default_codenames(role)
    for row in RolePermission.objects.filter(role=role):
        if row.codename not in PERMISSIONS:
            continue
        if row.enabled:
            effective.add(row.codename)
        else:
            effective.discard(row.codename)
    return frozenset(effective)


def codenames_for(user):
    """Effective set for one account, memoized on that instance only."""
    if not getattr(user, "is_authenticated", False):
        return frozenset()
    role = getattr(user, "role", None)
    if role not in ALL_STAFF:
        # Students have no staff capability, whatever the matrix holds.
        return frozenset()
    cached = getattr(user, "_icare_permissions", None)
    if cached is None:
        cached = role_codenames(role)
        try:
            user._icare_permissions = cached
        except AttributeError:  # pragma: no cover - exotic user stand-ins
            pass
    return cached


def has_permission(user, codename):
    """Backend source of truth. Never trust a frontend check for this."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if not getattr(user, "is_active", False) or getattr(user, "is_deleted", False):
        return False
    return codename in codenames_for(user)


def matrix():
    """Everything the admin permission screen needs, in display order."""
    grouped = []
    for category in CATEGORY_ORDER:
        items = [
            {
                "codename": code,
                "label": spec["label"],
                "description": spec["description"],
            }
            for code, spec in PERMISSIONS.items()
            if spec["category"] == category
        ]
        if items:
            grouped.append({"category": category, "permissions": items})

    roles = []
    for role in ALL_STAFF:
        effective = role_codenames(role)
        roles.append(
            {
                "role": role,
                "label": dict(RolePermission._meta.model.ROLE_LABELS)[role]
                if hasattr(RolePermission._meta.model, "ROLE_LABELS")
                else role,
                "permissions": sorted(effective),
            }
        )
    return {"categories": grouped, "roles": roles}


def set_role_permission(role, codename, enabled, actor=None):
    """Apply one switch, refusing changes that would cause a lockout."""
    if codename not in PERMISSIONS:
        raise ValidationError({"codename": "Unknown permission."})

    if (
        codename == "system.manage_permissions"
        and not enabled
        and role == "admin"
    ):
        raise PermissionLockout(
            {
                "codename": (
                    "Administrators must keep the ability to manage permissions, "
                    "otherwise nobody can change this matrix again."
                )
            }
        )

    default_value = codename in default_codenames(role)
    row, created = RolePermission.objects.get_or_create(
        role=role, codename=codename, defaults={"enabled": enabled}
    )
    if created:
        # The previous *effective* value of a brand new row is the registry
        # default, not the value the row was just created with.
        previous = default_value
    else:
        previous = row.enabled
        if row.enabled != enabled:
            row.enabled = enabled
            row.updated_by = actor if getattr(actor, "pk", None) else None
            row.save(update_fields=["enabled", "updated_by", "updated_at"])
    invalidate_cache(actor)
    return previous, row


def admin_lockout_safe():
    """True when at least one role can still reach this matrix."""
    return any(
        "system.manage_permissions" in role_codenames(role) for role in ALL_STAFF
    )
