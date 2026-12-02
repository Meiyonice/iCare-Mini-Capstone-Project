"""Small helper so every app records audit entries the same way."""

from audit.models import AuditCategory, AuditLog


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def category_for(action):
    """Group an action into the security, account, report or system trail."""
    if action.startswith(("auth.", "security.", "disclosure.")):
        return AuditCategory.SECURITY
    if action.startswith(("user.", "role.", "account.")):
        return AuditCategory.ACCOUNT
    if action.startswith("report."):
        return AuditCategory.REPORT
    return AuditCategory.SYSTEM


def _anonymous_actor(target, actor):
    """
    Never write a student's identity onto an anonymous report's trail.

    Staff-facing report data is already masked, but an audit line such as
    "Ana Reyes created report #1012" would defeat anonymity. The action is still
    recorded; only the actor link and name are dropped.
    """
    if target is None or actor is None:
        return False
    try:
        from reports.models import Report, ReportType
    except Exception:  # pragma: no cover - only during unusual startup states
        return False
    if not isinstance(target, Report):
        return False
    if target.report_type != ReportType.ANONYMOUS:
        return False
    return getattr(actor, "role", "") == "student"


def record(action, *, actor=None, target=None, request=None, **metadata):
    """
    Write one audit entry.

        record("report.status_changed", actor=request.user, target=report,
               request=request, from_status=old, to_status=new)
    """
    target_type = target_id = ""
    if target is not None:
        target_type = target.__class__.__name__
        target_id = str(getattr(target, "pk", ""))

    authenticated = getattr(actor, "is_authenticated", False)
    actor_obj = actor if authenticated else None

    if _anonymous_actor(target, actor_obj):
        actor_obj = None
        actor_name = "Anonymous student"
        metadata = {**metadata, "actor_redacted": True}
    else:
        actor_name = actor_obj.display_name if actor_obj else ""

    return AuditLog.objects.create(
        actor=actor_obj,
        actor_name=actor_name,
        category=category_for(action),
        action=action,
        target_type=target_type,
        target_id=target_id,
        metadata=metadata or {},
        ip_address=client_ip(request) if request is not None else None,
        user_agent=(request.META.get("HTTP_USER_AGENT", "")[:255] if request is not None else ""),
    )
