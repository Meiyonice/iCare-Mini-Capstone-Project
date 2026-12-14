"""
Django settings for the iCare backend (School Anonymous and Confidential
Reporting and Management System).

Everything configurable is read from backend/.env (see .env.example). The
fallbacks below keep `manage.py runserver` working on a fresh clone, and any
fallback that would be unsafe in production is guarded by DEBUG.
"""

import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    value = os.getenv(name, default)
    return [item.strip() for item in value.split(",") if item.strip()]


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "django-insecure-dev-only-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")

# A phone running Expo Go reaches Django by the computer's LAN address, not
# 127.0.0.1, and that address can change with DHCP. In development, add this
# machine's own IPv4 addresses so ALLOWED_HOSTS does not have to be edited
# after every network change. Production uses only the configured hosts.
if DEBUG:
    import socket

    def _local_ipv4_addresses():
        addresses = set()
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                addresses.add(info[4][0])
        except OSError:
            pass
        # The address used to reach the internet is the one a phone on the same
        # network will use even when the hostname lookup above is incomplete.
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                probe.connect(("8.8.8.8", 80))
                addresses.add(probe.getsockname()[0])
            finally:
                probe.close()
        except OSError:
            pass
        return {address for address in addresses if address and not address.startswith("127.")}

    ALLOWED_HOSTS = sorted({*ALLOWED_HOSTS, *_local_ipv4_addresses()})

if not DEBUG and SECRET_KEY.startswith("django-insecure"):
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be set to a real random value when DEBUG is off."
    )

INSTALLED_APPS = [
    # daphne must precede staticfiles so `manage.py runserver` serves ASGI,
    # which is what carries the conversation WebSocket in development.
    "daphne",
    # The built-in administration site is for Django superusers only. The
    # custom installer keeps ordinary staff and students out (see
    # config/admin_site.py); the iCare dashboard is a separate web app.
    "config.apps.SuperuserAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "channels",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    # Local apps
    "sis",
    "accounts",
    "reports",
    "audit",
    "announcements",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # WhiteNoise serves collected static files (the Django admin's CSS in
    # particular) from the app process. It belongs directly after the security
    # middleware so it can answer before authentication and routing.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    # CorsMiddleware must sit above CommonMiddleware and as high as possible.
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# --- Live conversation ------------------------------------------------------
# A WebSocket carries only a small "this thread changed" doorbell. Clients then
# re-fetch through the existing REST endpoints, so permissions, internal-note
# filtering, read markers and ordering stay exactly as they are over HTTP.
#
# On Render, Key Value supplies REDIS_URL so a broadcast reaches clients
# connected to any uvicorn worker. Locally there is no Redis: the in-memory
# layer is enough while `runserver` is a single process.
REDIS_URL = os.getenv("REDIS_URL", "").strip()
if REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [REDIS_URL]},
        }
    }
else:
    CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    }

# --- Database ---------------------------------------------------------------
# SQLite for development. Set POSTGRES_DB (and friends) in .env to switch to
# PostgreSQL; the psycopg driver is already in requirements.txt.
if os.getenv("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB"),
            "USER": os.getenv("POSTGRES_USER", "postgres"),
            "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
            "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# --- Authentication ---------------------------------------------------------
# Students verify once against the simulated SIS (sis.StudentRecord) and use
# their iCare account for every later login.
AUTH_USER_MODEL = "accounts.User"

# Dotted path to the SIS provider. Swap this for a client of the school's real
# SIS later; it only needs authenticate() and get_enrollment().
SIS_PROVIDER = "sis.providers.SimulatedSISProvider"

# Django's own validators plus one character-class rule. The numbers live in
# accounts/password_policy.py so the API can publish the exact same policy to
# the web and mobile forms (see POLICY_VERSION there).
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "accounts.password_policy.ComplexityValidator",
     "OPTIONS": {"min_length": 12}},
]

# The demo sign-in cards (web and mobile) are served by the API, so they are
# switched off by the same flag that decides whether they may appear at all.
# Development has them on; a deployment with DEBUG off has them off unless it
# deliberately turns them back on for a demo.
DEMO_ACCOUNTS = env_bool("ICARE_DEMO_ACCOUNTS", DEBUG)

# --- Django REST Framework --------------------------------------------------
REST_FRAMEWORK = {
    # Enforces the student grace period on every authenticated request, not
    # only at login.
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "accounts.authentication.AccessAwareJWTAuthentication",
    ),
    # Secure by default: every endpoint is closed unless a view opens it
    # explicitly (login, register, health).
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ),
    # "auth" covers the public verify / register / login endpoints and the
    # SIS-verified student password reset.
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "600/min",
        "auth": "10/min",
        # Email recovery. Each window is short-lived, so a throttled person is
        # delayed, never permanently locked out.
        "recovery_account": "3/hour",
        "recovery_ip": "10/hour",
        "recovery_confirm": "10/hour",
        # The reset page checks its link on every open, so this budget is
        # separate from, and looser than, the one for redeeming it.
        "recovery_check": "60/hour",
        "email_verify": "5/hour",
        # Staff invitation links are opened often (the page re-checks the link),
        # but redeeming one is a password attempt and stays tight.
        "invitation_check": "60/hour",
        "invitation_accept": "10/hour",
    },
    "DATETIME_FORMAT": "iso-8601",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# --- Email ------------------------------------------------------------------
# Real delivery is selected explicitly with EMAIL_PROVIDER:
#   * smtp    — any SMTP account (Gmail, Workspace, school mail);
#   * console — prints messages in the runserver terminal, DEBUG only.
# Leaving EMAIL_PROVIDER unset falls back to SMTP when EMAIL_* values are set,
# otherwise the console when DEBUG is on. A half-configured mailer fails
# loudly instead of printing links into the terminal.
EMAIL_HOST = os.getenv("EMAIL_HOST", "").strip()
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "").strip()
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
EMAIL_TIMEOUT = int(os.getenv("EMAIL_TIMEOUT", "10"))
DEFAULT_FROM_EMAIL = os.getenv(
    "DEFAULT_FROM_EMAIL", "iCare <no-reply@icare.local>"
).strip()

# How long a staff invitation link stays usable. School staff can be slow to
# read email, so the default is a week; it is a setting, not a constant in the
# invitation code, so it can be changed without a code change.
def _positive_int_env(name, default):
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} must be a whole number of days.") from exc
    if value < 1:
        raise ImproperlyConfigured(f"{name} must be at least 1 day.")
    return value


STAFF_INVITATION_TTL_DAYS = _positive_int_env("STAFF_INVITATION_TTL_DAYS", 7)

# Phone alerts. The message is always the same general sentence (see
# accounts/push.py): a lock screen must not say who wrote, about what, or which
# report. Set PUSH_NOTIFICATIONS_ENABLED=0 to stop sending without a deploy.
PUSH_NOTIFICATIONS_ENABLED = env_bool("PUSH_NOTIFICATIONS_ENABLED", True)

# Leftover Resend settings must not be silently ignored: that would leave an
# install printing recovery links to the console without sending any mail.
# Resend support was removed in favour of the SMTP account in EMAIL_*.
if os.getenv("RESEND_API_KEY", "").strip() or os.getenv(
    "RESEND_FROM_EMAIL", ""
).strip():
    raise ImproperlyConfigured(
        "Resend is no longer supported. Delete RESEND_API_KEY and "
        "RESEND_FROM_EMAIL from backend/.env and configure the EMAIL_* SMTP "
        "values instead."
    )

# The explicit selector. Empty means "auto" for older .env files.
EMAIL_PROVIDER_EXPLICIT = os.getenv("EMAIL_PROVIDER", "").strip().lower()
if EMAIL_PROVIDER_EXPLICIT not in {"", "smtp", "console"}:
    raise ImproperlyConfigured(
        "EMAIL_PROVIDER must be one of: smtp, console (or left empty for "
        f"automatic selection); got {EMAIL_PROVIDER_EXPLICIT!r}."
    )

# Any of these being set means the operator intends real delivery.
EMAIL_SMTP_CONFIGURED = bool(EMAIL_HOST or EMAIL_HOST_USER or EMAIL_HOST_PASSWORD)
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "").strip()

if EMAIL_PROVIDER_EXPLICIT == "smtp" and EMAIL_BACKEND and not EMAIL_BACKEND.endswith(
    "smtp.EmailBackend"
):
    raise ImproperlyConfigured(
        "EMAIL_PROVIDER=smtp requires the SMTP email backend; "
        f"{EMAIL_BACKEND!r} would disable real delivery."
    )

if EMAIL_PROVIDER_EXPLICIT == "console" and EMAIL_BACKEND and not EMAIL_BACKEND.endswith(
    "console.EmailBackend"
):
    raise ImproperlyConfigured(
        "EMAIL_PROVIDER=console requires the console email backend; "
        f"{EMAIL_BACKEND!r} would send real mail."
    )

if not EMAIL_BACKEND:
    if EMAIL_PROVIDER_EXPLICIT == "console":
        EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    elif EMAIL_PROVIDER_EXPLICIT == "smtp":
        EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    elif EMAIL_SMTP_CONFIGURED:
        EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    elif DEBUG:
        EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    else:
        EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"

if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured("EMAIL_USE_TLS and EMAIL_USE_SSL cannot both be enabled.")

if EMAIL_BACKEND.endswith("smtp.EmailBackend") and not EMAIL_HOST:
    raise ImproperlyConfigured(
        "EMAIL_HOST is not set. Configure an SMTP account (EMAIL_PROVIDER=smtp "
        "with the EMAIL_* values) in backend/.env, or explicitly choose the "
        "console backend for development."
    )

# Gmail needs an authenticated account and an App Password; catching this at
# startup is friendlier than a 502 on the first recovery request.
if EMAIL_BACKEND.endswith("smtp.EmailBackend") and EMAIL_HOST.lower() == "smtp.gmail.com":
    if not EMAIL_HOST_USER:
        raise ImproperlyConfigured(
            "Gmail requires EMAIL_HOST_USER, the full sending Gmail address."
        )
    if not EMAIL_HOST_PASSWORD:
        raise ImproperlyConfigured(
            "Gmail requires EMAIL_HOST_PASSWORD to hold a Google App Password "
            "(16 characters, not the normal account password)."
        )
    # Gmail sends as the signed-in account (or a verified alias), so the
    # placeholder sender would be rejected. Default to the account address.
    if not os.getenv("DEFAULT_FROM_EMAIL", "").strip():
        DEFAULT_FROM_EMAIL = f"iCare <{EMAIL_HOST_USER}>"

if not DEBUG and EMAIL_BACKEND.endswith("console.EmailBackend"):
    raise ImproperlyConfigured(
        "The console email backend cannot be used when DEBUG is off. Configure "
        "SMTP in backend/.env."
    )

if EMAIL_PROVIDER_EXPLICIT:
    EMAIL_PROVIDER = EMAIL_PROVIDER_EXPLICIT
elif EMAIL_BACKEND.endswith("smtp.EmailBackend"):
    EMAIL_PROVIDER = "smtp"
elif EMAIL_BACKEND.endswith("console.EmailBackend"):
    EMAIL_PROVIDER = "console"
else:
    EMAIL_PROVIDER = "custom"

# Where recovery and verification links open. It must be the web app that
# serves /reset-password and /verify-email. An empty value would produce a
# relative link in an email, so fall back to the development address instead.
FRONTEND_BASE_URL = (
    os.getenv("FRONTEND_BASE_URL", "").strip() or "http://127.0.0.1:5173"
).rstrip("/")
if not FRONTEND_BASE_URL.startswith(("http://", "https://")):
    raise ImproperlyConfigured(
        "FRONTEND_BASE_URL must be an absolute http:// or https:// address so "
        "links in email are clickable."
    )

# --- CORS -------------------------------------------------------------------
# Both frontends talk to this API over HTTP with a Bearer token, so cookies are
# not used cross-origin (no CORS_ALLOW_CREDENTIALS).
# 5173 = web dashboard (Vite), 8081 = Expo web dev server.
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS",
    "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8081,http://localhost:8081",
)

# In development the Expo web preview is also opened from the phone's browser
# at http://<LAN-IP>:8081, and the dashboard may be opened from another device
# at http://<LAN-IP>:5173. Those origins change with DHCP, so allow the private
# IPv4 ranges rather than requiring an edit after every network change. This is
# DEBUG-only; production uses the explicit CORS_ALLOWED_ORIGINS above.
if DEBUG:
    CORS_ALLOWED_ORIGIN_REGEXES = [
        r"^http://(?:localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
        r"|192\.168\.\d{1,3}\.\d{1,3}"
        r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}):\d+$",
    ]

CSRF_TRUSTED_ORIGINS = env_list(
    "CSRF_TRUSTED_ORIGINS",
    "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8081,http://localhost:8081",
)

# --- Internationalisation ---------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True

# --- Static and media -------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# WhiteNoise compresses and fingerprints collected static files. The manifest is
# deliberately not used: a missing reference then degrades to a normal URL
# instead of raising at request time.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# Evidence uploads (bare user input, validated later by serializers). A host
# with an ephemeral disk must point this at a persistent volume, or every
# restart loses uploaded evidence and avatars.
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.getenv("ICARE_MEDIA_ROOT", "").strip() or (BASE_DIR / "media"))

# --- Deployment and maintenance --------------------------------------------
# The System metrics page reads these. Development is the safe default; a
# deployment sets ICARE_ENVIRONMENT=production so unsafe values are reported
# as errors instead of silently accepted.
DEPLOYMENT_ENV = (
    os.getenv("ICARE_ENVIRONMENT", "").strip().lower()
    or ("development" if DEBUG else "production")
)

# Database backups written by `manage.py backup_database`. The folder is kept
# outside the database file so a damaged database cannot take its copies with it.
# A deployment should point ICARE_BACKUP_DIR at its backup volume.
BACKUP_DIR = Path(
    os.getenv("ICARE_BACKUP_DIR", "").strip() or (BASE_DIR / "backups")
)
BACKUP_INTERVAL_HOURS = int(os.getenv("ICARE_BACKUP_INTERVAL_HOURS", "24"))

# Disk thresholds shown on the storage panel.
STORAGE_WARNING_PERCENT = float(os.getenv("ICARE_STORAGE_WARNING_PERCENT", "85"))
STORAGE_ERROR_PERCENT = float(os.getenv("ICARE_STORAGE_ERROR_PERCENT", "95"))

DATA_UPLOAD_MAX_MEMORY_SIZE = 25 * 1024 * 1024   # 25 MB request body
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024   # 10 MB per file
DATA_UPLOAD_MAX_NUMBER_FILES = 10

# --- Production hardening ---------------------------------------------------
# Applied automatically whenever DEBUG is off, so a deployment cannot forget
# them. Development still runs on plain HTTP between the local Vite/Expo
# servers and 127.0.0.1:8000 (the values are documented in .env.example).
if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_REFERRER_POLICY = "same-origin"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "[{levelname}] {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
