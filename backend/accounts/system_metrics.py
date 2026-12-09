"""Real measurements for the administrator's System metrics page.

Every figure here is measured from this API process, its configured database,
its configured evidence storage and its configured mail sender. A figure that
cannot be measured is returned as ``None`` together with a warning or an error,
never as a made-up number.

Secrets never leave this module. The SMTP sender address, the SMTP password and
full filesystem paths are excluded from the payload; the mail check reports the
service name and the failure kind only.
"""

import json
import os
import platform
import shutil
import smtplib
import socket
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import django
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.models import Count
from django.utils import timezone

# Rough process start; Django keeps no boot timestamp. The response labels the
# figure as approximate instead of presenting it as exact.
PROCESS_STARTED_AT = time.time()

EMAIL_CACHE_KEY = "icare.system.email_health"
EMAIL_REFRESH_KEY = "icare.system.email_refresh"
# A result younger than this is served without any new connection attempt.
EMAIL_CACHE_SECONDS = 600
# The last result is kept far longer, so a page load can always show it.
EMAIL_CACHE_TTL_SECONDS = 86400
# At most one background attempt per window, even while the page is reloaded.
EMAIL_REFRESH_SECONDS = 30

SECURITY = "security"
ACCOUNT = "account"
OPERATIONAL = "operational"
WARNING = "warning"
ERROR = "error"

BACKUP_FILE_PATTERNS = ("icare-backup-*.sqlite3", "*.backup-*.sqlite3")
BACKUP_STATE_FILE = "backup-state.json"


def _now():
    return timezone.now()


def _path_label(path):
    """A short label for a configured folder, never an absolute path."""
    try:
        relative = Path(path).resolve().relative_to(Path(settings.BASE_DIR).resolve())
        return f"{relative.as_posix()}/"
    except (ValueError, OSError):
        return f"{Path(path).name or 'storage'}/"


def _dir_size(path):
    total = files = 0
    for root, _dirs, names in os.walk(path):
        for name in names:
            try:
                info = os.stat(os.path.join(root, name))
            except OSError:
                continue
            total += info.st_size
            files += 1
    return total, files


def _folder_is_writable(path):
    """Prove the evidence folder accepts a write, without leaving anything."""
    try:
        with tempfile.NamedTemporaryFile(dir=path, prefix=".icare-check-", delete=True):
            return True
    except OSError:
        return False


# --- Database ---------------------------------------------------------------


def _database_check():
    started = time.perf_counter()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return {
            "status": ERROR,
            "summary": "Unreachable",
            "detail": "The API cannot reach its database. Check the database service and its settings.",
            "latency_ms": None,
            "integrity": "unknown",
        }
    latency = round((time.perf_counter() - started) * 1000, 1)

    integrity = "not checked"
    if connection.vendor == "sqlite":
        try:
            with connection.cursor() as cursor:
                cursor.execute("PRAGMA quick_check")
                rows = cursor.fetchall()
            answer = "; ".join(str(row[0]) for row in rows).strip().lower()
            integrity = "ok" if answer == "ok" else "problem"
        except Exception:
            integrity = "unknown"

    if integrity == "problem":
        return {
            "status": ERROR,
            "summary": "Integrity problem",
            "detail": "The database answered, but its integrity check reported a problem. Restore the newest backup and check the disk.",
            "latency_ms": latency,
            "integrity": integrity,
        }

    status = OPERATIONAL
    summary = "Connected"
    detail = f"The API reached the database in {latency} ms."
    if integrity == "ok":
        detail += " The integrity check passed."
    elif integrity == "unknown":
        status = WARNING
        summary = "Connected, check skipped"
        detail += " The integrity check could not run."
    return {
        "status": status,
        "summary": summary,
        "detail": detail,
        "latency_ms": latency,
        "integrity": integrity,
    }


def _database_size_bytes():
    try:
        if connection.vendor == "sqlite":
            name = connection.settings_dict.get("NAME")
            if name and "memory:" not in str(name) and not str(name).startswith("file:"):
                return os.path.getsize(name)
            return None
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_database_size(current_database())")
                return int(cursor.fetchone()[0])
    except Exception:
        return None
    return None


# --- Email ------------------------------------------------------------------


def _mail_service_name():
    host = (getattr(settings, "EMAIL_HOST", "") or "").strip().lower()
    if host.endswith("gmail.com"):
        return "Gmail SMTP"
    if host:
        return "SMTP server"
    return "Mail sender"


def _encryption_label():
    if getattr(settings, "EMAIL_USE_SSL", False):
        return "SSL"
    if getattr(settings, "EMAIL_USE_TLS", False):
        return "TLS"
    return "no encryption"


def _mail_base():
    return {
        "provider": getattr(settings, "EMAIL_PROVIDER", ""),
        "service": _mail_service_name(),
    }


def _email_instant_check():
    """Answer from the settings alone when no connection test is needed.

    Those answers are free, so they stay synchronous. Only the SMTP connection
    test can be slow, and that one runs in a background thread.
    """
    backend = getattr(settings, "EMAIL_BACKEND", "")
    service = _mail_service_name()

    if backend.endswith("console.EmailBackend"):
        return {
            **_mail_base(),
            "status": WARNING,
            "summary": "Development console",
            "detail": "Messages print in the server log and are not delivered. Configure the SMTP sender before real use.",
            "delivery": "console",
        }
    if not backend.endswith("smtp.EmailBackend"):
        return {
            **_mail_base(),
            "status": ERROR,
            "summary": "Not configured",
            "detail": "No supported mail sender is active. Recovery email cannot be delivered.",
            "delivery": "none",
        }

    host = (getattr(settings, "EMAIL_HOST", "") or "").strip()
    user = (getattr(settings, "EMAIL_HOST_USER", "") or "").strip()
    password = getattr(settings, "EMAIL_HOST_PASSWORD", "") or ""
    is_gmail = host.lower().endswith("gmail.com")

    missing = []
    if not host:
        missing.append("server address")
    if is_gmail and not user:
        missing.append("sender account")
    if is_gmail and not password:
        missing.append("app password")
    if missing:
        return {
            **_mail_base(),
            "status": ERROR,
            "summary": "Incomplete settings",
            "detail": f"The {service} settings are missing the {', '.join(missing)}. Recovery email cannot be delivered.",
            "delivery": "smtp",
        }
    return None


def _email_connection_check():
    """Open one SMTP connection and sign in. Slow, so never run in a request."""
    host = (getattr(settings, "EMAIL_HOST", "") or "").strip()
    port = int(getattr(settings, "EMAIL_PORT", 587) or 587)
    user = (getattr(settings, "EMAIL_HOST_USER", "") or "").strip()
    password = getattr(settings, "EMAIL_HOST_PASSWORD", "") or ""
    service = _mail_service_name()

    timeout = max(3, min(int(getattr(settings, "EMAIL_TIMEOUT", 10) or 10), 6))
    server = None
    try:
        if getattr(settings, "EMAIL_USE_SSL", False):
            server = smtplib.SMTP_SSL(host, port, timeout=timeout)
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
        server.ehlo()
        if getattr(settings, "EMAIL_USE_TLS", False) and not getattr(
            settings, "EMAIL_USE_SSL", False
        ):
            server.starttls()
            server.ehlo()
        if user:
            server.login(user, password)
    except smtplib.SMTPAuthenticationError:
        return {
            **_mail_base(),
            "status": ERROR,
            "summary": "Login refused",
            "detail": f"The {service} account rejected its sign-in. Replace the app password, then run manage.py check_email.",
            "delivery": "smtp",
        }
    except (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected, socket.timeout, OSError):
        return {
            **_mail_base(),
            "status": ERROR,
            "summary": "Not reachable",
            "detail": f"The {service} server did not answer within {timeout} seconds. Check the network and the mail settings.",
            "delivery": "smtp",
        }
    except smtplib.SMTPException:
        return {
            **_mail_base(),
            "status": ERROR,
            "summary": "Protocol error",
            "detail": f"The {service} server reported a protocol error. Check the port and the encryption setting.",
            "delivery": "smtp",
        }
    finally:
        if server is not None:
            try:
                server.quit()
            except Exception:
                pass

    login = "The login was accepted" if user else "The server answered"
    return {
        **_mail_base(),
        "status": OPERATIONAL,
        "summary": "Delivering",
        "detail": f"{login} by {service} with {_encryption_label()}. No test message was sent.",
        "delivery": "smtp",
    }


def _email_refresh_worker():
    try:
        result = _email_connection_check()
        cache.set(
            EMAIL_CACHE_KEY, {**result, "checked_at": _now()}, EMAIL_CACHE_TTL_SECONDS
        )
    except Exception:
        # A failed worker must never break a request or leave a lock behind;
        # the next page load tries again after the guard expires.
        pass


def _start_email_refresh():
    """Start one background check. Return True only if this call started it."""
    if cache.get(EMAIL_REFRESH_KEY):
        return False
    cache.set(EMAIL_REFRESH_KEY, True, EMAIL_REFRESH_SECONDS)
    threading.Thread(
        target=_email_refresh_worker, name="icare-mail-health", daemon=True
    ).start()
    return True


def _email_payload_for_page():
    """Return at once: fresh cache, the last known result, or "checking"."""
    instant = _email_instant_check()
    if instant is not None:
        return {**instant, "checked_at": _now(), "checking": False, "stale": False}

    cached = cache.get(EMAIL_CACHE_KEY)
    if cached:
        age = (_now() - cached["checked_at"]).total_seconds()
        if age <= EMAIL_CACHE_SECONDS:
            return {**cached, "checking": False, "stale": False}
        requested = _start_email_refresh()
        return {
            **cached,
            "detail": f"{cached['detail']} Re-checking now.",
            "checking": bool(requested or cache.get(EMAIL_REFRESH_KEY)),
            "stale": True,
        }

    _start_email_refresh()
    return {
        **_mail_base(),
        "checked_at": None,
        "status": "checking",
        "summary": "Checking",
        "detail": "The first mail check is running in the background. This page does not wait for it.",
        "delivery": "unknown",
        "checking": True,
        "stale": False,
    }


# --- Storage ----------------------------------------------------------------


def _storage_payload():
    media_root = Path(settings.MEDIA_ROOT)
    media_size = media_files = None
    writable = False
    if media_root.exists():
        media_size, media_files = _dir_size(media_root)
        writable = _folder_is_writable(media_root)

    warning_percent = float(getattr(settings, "STORAGE_WARNING_PERCENT", 85) or 85)
    error_percent = float(getattr(settings, "STORAGE_ERROR_PERCENT", 95) or 95)

    disk_total = disk_used = disk_free = None
    disk_percent = None
    try:
        usage = shutil.disk_usage(media_root if media_root.exists() else settings.BASE_DIR)
        disk_total, disk_free = usage.total, usage.free
        disk_used = usage.total - usage.free
        if disk_total:
            disk_percent = round(disk_used / disk_total * 100, 1)
    except OSError:
        pass

    warnings = []
    status = OPERATIONAL
    if not media_root.exists():
        status = ERROR
        warnings.append(
            "The evidence folder does not exist. Reports with photos cannot save files until it is created."
        )
    elif not writable:
        status = ERROR
        warnings.append(
            "The evidence folder is not writable. Check its permissions or the storage settings."
        )

    if disk_percent is not None:
        if disk_percent >= error_percent:
            status = ERROR
            warnings.append(
                f"Disk usage is {disk_percent}% of {_gigabytes(disk_total)}. Free space is almost gone."
            )
        elif disk_percent >= warning_percent:
            if status == OPERATIONAL:
                status = WARNING
            warnings.append(
                f"Disk usage is {disk_percent}%. Plan maintenance before it reaches {error_percent:.0f}%."
            )

    detail = "Evidence files can be written." if writable else "Evidence storage is not ready."
    if disk_percent is not None:
        detail += f" The disk is {disk_percent}% used."

    if status == OPERATIONAL:
        summary = "Writable"
    elif not media_root.exists():
        summary = "Missing"
    elif not writable:
        summary = "Read only"
    else:
        summary = "Low disk space"
    return {
        "status": status,
        "summary": summary,
        "detail": detail,
        "warnings": warnings,
        "disk": {
            "total_bytes": disk_total,
            "used_bytes": disk_used,
            "free_bytes": disk_free,
            "used_percent": disk_percent,
            "warning_percent": warning_percent,
            "error_percent": error_percent,
        },
        "evidence": {
            "size_bytes": media_size,
            "files": media_files,
            "writable": writable,
            "exists": media_root.exists(),
            "location_label": _path_label(media_root),
        },
        "database": {
            "engine": connection.vendor,
            "size_bytes": _database_size_bytes(),
            "location_label": _database_location_label(),
        },
    }


def _gigabytes(value):
    if value is None:
        return "unknown size"
    return f"{value / (1024 ** 3):.0f} GB"


def _database_location_label():
    if connection.vendor == "sqlite":
        return "local database file"
    return "database server"


# --- Backup -----------------------------------------------------------------


def _backup_dir():
    configured = getattr(settings, "BACKUP_DIR", None)
    if configured:
        return Path(configured)
    return Path(settings.BASE_DIR) / "backups"


def _backup_files(directory):
    found = {}
    for pattern in BACKUP_FILE_PATTERNS:
        for path in directory.glob(pattern):
            if path.is_file():
                found[path] = path.stat().st_mtime
    return sorted(found.items(), key=lambda item: item[1], reverse=True)


def _read_backup_state(directory):
    try:
        with open(directory / BACKUP_STATE_FILE, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _backup_payload():
    directory = _backup_dir()
    interval = int(getattr(settings, "BACKUP_INTERVAL_HOURS", 24) or 24)
    files = _backup_files(directory)
    state = _read_backup_state(directory)

    result = {
        "status": WARNING,
        "summary": "No backup yet",
        "detail": (
            "No database backup was found. Run manage.py backup_database to write one, "
            "and run it on a daily schedule."
        ),
        "last_backup_at": None,
        "last_backup_size_bytes": None,
        "age_hours": None,
        "count": len(files),
        "interval_hours": interval,
        "next_due_at": None,
        "last_attempt_at": state.get("last_attempt_at"),
        "last_attempt_status": state.get("last_attempt_status") or "unknown",
        "directory_label": _path_label(directory),
    }

    if files:
        newest, _mtime = files[0]
        try:
            info = newest.stat()
        except OSError:
            info = None
        last = (
            datetime.fromtimestamp(info.st_mtime, tz=timezone.get_current_timezone())
            if info
            else None
        )
        if last is not None:
            age = round((_now() - last).total_seconds() / 3600, 1)
            due = last + timedelta(hours=interval)
            overdue = age > interval
            if age < 1:
                minutes = max(1, round(age * 60))
                age_label = f"{minutes} minute{'s' if minutes != 1 else ''}"
            else:
                age_label = f"{age} hours"
            result.update(
                {
                    "status": WARNING if overdue else OPERATIONAL,
                    "summary": "Overdue" if overdue else "Current",
                    "detail": (
                        f"The newest backup is {age_label} old. The schedule allows {interval} hours."
                        if overdue
                        else f"The newest backup is {age_label} old."
                    ),
                    "last_backup_at": last,
                    "last_backup_size_bytes": info.st_size if info else None,
                    "age_hours": age,
                    "next_due_at": due,
                }
            )

    if result["last_attempt_status"] == "failed":
        result.update(
            {
                "status": ERROR,
                "summary": "Last attempt failed",
                "detail": (
                    state.get("detail")
                    or "The most recent backup attempt failed. Run manage.py backup_database and read its output."
                ),
            }
        )

    return result


# --- Security and activity --------------------------------------------------


def _failed_key_counts(queryset):
    """How many addresses and account IDs had repeated failures, without names."""
    addresses = {}
    accounts = {}
    for ip_address, metadata in queryset.values_list("ip_address", "metadata"):
        if ip_address:
            addresses[ip_address] = addresses.get(ip_address, 0) + 1
        name = ""
        if isinstance(metadata, dict):
            name = str(metadata.get("username") or "").strip().lower()
        if name:
            accounts[name] = accounts.get(name, 0) + 1
    return (
        sum(1 for count in addresses.values() if count >= 5),
        sum(1 for count in accounts.values() if count >= 3),
    )


def _security_payload():
    now = _now()
    since = now - timedelta(hours=24)
    previous = now - timedelta(hours=48)

    from audit.models import AuditCategory, AuditLog

    recent = AuditLog.objects.filter(created_at__gte=since)
    earlier = AuditLog.objects.filter(created_at__gte=previous, created_at__lt=since)
    failed_recent = recent.filter(action="auth.login_failed")
    failed_earlier = earlier.filter(action="auth.login_failed")

    security_events = recent.filter(category=AuditCategory.SECURITY).count()
    security_before = earlier.filter(category=AuditCategory.SECURITY).count()
    recoveries = recent.filter(action__startswith="auth.password_reset").count() + recent.filter(
        action="auth.recovery_requested"
    ).count()
    account_changes = recent.filter(action__startswith=("user.", "account.")).count()

    repeated_addresses, repeated_accounts = _failed_key_counts(failed_recent)
    surge = security_events >= 25 and security_events >= (security_before * 1.5)
    if surge:
        surge_detail = (
            f"Security events rose from {security_before} to {security_events} in the last 24 hours."
        )
    else:
        surge_detail = ""

    return {
        "failed_logins_24h": failed_recent.count(),
        "failed_logins_previous_24h": failed_earlier.count(),
        "failed_logins_1h": AuditLog.objects.filter(
            action="auth.login_failed", created_at__gte=now - timedelta(hours=1)
        ).count(),
        "repeated_addresses": repeated_addresses,
        "repeated_accounts": repeated_accounts,
        "audit_events_24h": recent.count(),
        "audit_events_previous_24h": earlier.count(),
        "security_events_24h": security_events,
        "security_events_previous_24h": security_before,
        "password_recoveries_24h": recoveries,
        "account_changes_24h": account_changes,
        "surge": {"detected": surge, "detail": surge_detail},
        "events_total": AuditLog.objects.count(),
    }


# --- Environment ------------------------------------------------------------


def _environment_payload():
    name = str(getattr(settings, "DEPLOYMENT_ENV", "") or "").lower()
    if name not in {"development", "staging", "production"}:
        name = "development" if settings.DEBUG else "production"
    debug = bool(settings.DEBUG)
    warnings = []

    if debug:
        warnings.append(
            {
                "severity": ERROR if name == "production" else WARNING,
                "message": (
                    "Debug mode is on. Error pages can show code, settings and paths."
                    if name == "production"
                    else "Debug mode is on. This is correct for local work; turn it off before deployment."
                ),
            }
        )
    if str(getattr(settings, "SECRET_KEY", "")).startswith("django-insecure"):
        warnings.append(
            {
                "severity": ERROR,
                "message": "DJANGO_SECRET_KEY still holds the development value. Set a long random value.",
            }
        )
    hosts = list(getattr(settings, "ALLOWED_HOSTS", []) or [])
    if "*" in hosts:
        warnings.append(
            {
                "severity": WARNING,
                "message": "DJANGO_ALLOWED_HOSTS accepts every host name. List the school domain instead.",
            }
        )
    elif name == "production" and hosts and all(
        host in {"127.0.0.1", "localhost"} for host in hosts
    ):
        warnings.append(
            {
                "severity": WARNING,
                "message": "DJANGO_ALLOWED_HOSTS only names this computer. Add the address students will use.",
            }
        )
    base_url = str(getattr(settings, "FRONTEND_BASE_URL", "") or "")
    if name == "production" and ("127.0.0.1" in base_url or "localhost" in base_url):
        warnings.append(
            {
                "severity": WARNING,
                "message": "FRONTEND_BASE_URL points at this computer, so email links will not open elsewhere.",
            }
        )
    return {"name": name, "label": name.capitalize(), "debug": debug, "warnings": warnings}


# --- Assembly ---------------------------------------------------------------


def collect():
    """Build the whole payload for GET /api/system/metrics/."""
    from accounts.models import Notification, Role, User
    from reports.models import Report, ReportStatus

    generated = _now()
    database = _database_check()
    email = _email_payload_for_page()
    storage = _storage_payload()
    backup = _backup_payload()
    security = _security_payload()
    environment = _environment_payload()

    since = generated - timedelta(hours=24)
    reports_created = Report.objects.filter(created_at__gte=since).count()

    health = [
        {
            "id": "api",
            "label": "Backend API",
            "status": OPERATIONAL,
            "summary": "Responding",
            "detail": "This server answered the metrics request.",
            "checked_at": generated,
            "latency_ms": None,
        },
        {
            "id": "database",
            "label": "Database",
            "status": database["status"],
            "summary": database["summary"],
            "detail": database["detail"],
            "checked_at": generated,
            "latency_ms": database["latency_ms"],
        },
        {
            "id": "email",
            "label": email["service"],
            "provider": email["provider"],
            "status": email["status"],
            "summary": email["summary"],
            "detail": email["detail"],
            "checked_at": email["checked_at"],
            "checking": email["checking"],
            "stale": email["stale"],
            "latency_ms": None,
        },
        {
            "id": "storage",
            "label": "Evidence storage",
            "status": storage["status"],
            "summary": storage["summary"],
            "detail": storage["detail"],
            "checked_at": generated,
            "latency_ms": None,
        },
        {
            "id": "backup",
            "label": "Database backup",
            "status": backup["status"],
            "summary": backup["summary"],
            "detail": backup["detail"],
            "checked_at": generated,
            "latency_ms": None,
        },
    ]

    counts = {
        "users_total": User.objects.count(),
        "users_active": User.objects.filter(
            is_active=True, deleted_at__isnull=True
        ).count(),
        "users_deleted": User.objects.filter(deleted_at__isnull=False).count(),
        "students": User.objects.filter(
            role=Role.STUDENT, deleted_at__isnull=True
        ).count(),
        "personnel": User.objects.filter(
            role=Role.PERSONNEL, deleted_at__isnull=True
        ).count(),
        "administrators": User.objects.filter(
            role=Role.ADMIN, deleted_at__isnull=True
        ).count(),
        "reports_total": Report.objects.count(),
        "reports_open": Report.objects.exclude(
            status__in=[ReportStatus.RESOLVED, ReportStatus.CLOSED]
        ).count(),
        "notifications_unread": Notification.objects.filter(
            read_at__isnull=True
        ).count(),
    }

    activity = {
        "reports_created": reports_created,
        "reports_created_previous": Report.objects.filter(
            created_at__gte=since - timedelta(hours=24), created_at__lt=since
        ).count(),
        "audit_events": security["audit_events_24h"],
        "audit_events_previous": security["audit_events_previous_24h"],
    }

    return {
        "generated_at": generated,
        "environment": environment,
        "health": health,
        "counts": counts,
        "activity_24h": activity,
        "security": security,
        "storage": storage,
        "database": {
            "status": database["status"],
            "integrity": database["integrity"],
            "latency_ms": database["latency_ms"],
            "size_bytes": storage["database"]["size_bytes"],
            "size_note": (
                "Exact for SQLite; read from the server for PostgreSQL; "
                "unavailable for a remote database without a size query."
            ),
        },
        "backup": backup,
        "runtime": {
            "python": platform.python_version(),
            "django": django.get_version(),
            "database_engine": connection.vendor,
            "debug": environment["debug"],
            "environment": environment["label"],
            "time_zone": settings.TIME_ZONE,
            "server": platform.system(),
            "process_uptime_seconds": round(time.time() - PROCESS_STARTED_AT, 0),
            "process_uptime_note": "Approximate: measured from API process start.",
            "media_location_label": storage["evidence"]["location_label"],
            "backup_location_label": backup["directory_label"],
        },
        "notes": [
            "Values are measured from this API process, its database and its configured storage.",
            "No CPU or memory figures are shown because no monitoring agent is installed.",
            "The mail check opens a connection and signs in, but sends no message. Its result is cached for 10 minutes.",
        ],
    }
