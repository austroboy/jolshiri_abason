"""Settings for the Jolshiri Abashon Digital Platform (Django MVT).

Values come from environment variables so the same code runs on a laptop
and on the live server. See .env.example.
"""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(key, default=None):
    return os.environ.get(key, default)


def env_bool(key, default=False):
    return str(env(key, default)).lower() in ("1", "true", "yes", "on")


# Load a local .env file if present (simple parser, no extra dependency).
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    for _line in _env_file.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            _v = _v.split(" #", 1)[0].split("\t#", 1)[0].strip().strip('"').strip("'")
            os.environ.setdefault(_k.strip(), _v)

SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)
if not DEBUG and (SECRET_KEY.startswith("dev-only") or SECRET_KEY == "change-me" or len(SECRET_KEY) < 40):
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY to a long random value before running with DJANGO_DEBUG=false.")
ALLOWED_HOSTS = [h for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]
CSRF_TRUSTED_ORIGINS = [o for o in env("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "core",
    "accounts",
    "payments",
    "verification",
    "listings",
    "bidding",
    "messaging",
    "stays",
    "services",
    "accounting",
    "notifications",
    "operations",
    "assistant",
    "places",
]

MIDDLEWARE = [
    "core.realip.RealIPMiddleware",
    "core.nocache.FreshPagesMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.middleware.ActiveProfileMiddleware",
    "operations.audit.AuditMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.platform",
                "messaging.context_processors.unread",
                "notifications.context_processors.unread",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# SQLite for local use. Set DATABASE_URL-style values for PostgreSQL on the server.
if env("DB_ENGINE", "sqlite") == "postgres":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DB_NAME", "jolshiri"),
            "USER": env("DB_USER", "jolshiri"),
            "PASSWORD": env("DB_PASSWORD", ""),
            "HOST": env("DB_HOST", "localhost"),
            "PORT": env("DB_PORT", "5432"),
            "ATOMIC_REQUESTS": True,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "ATOMIC_REQUESTS": True,
        }
    }

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["accounts.backends.EmailOrMobileBackend"]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.Argon2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:choose_profile"
LOGOUT_REDIRECT_URL = "core:home"

LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("bn", "বাংলা")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Asia/Dhaka"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = env("STATIC_ROOT") or BASE_DIR / "staticfiles"
if not DEBUG and "test" not in sys.argv:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "core.storage.VersionedStaticStorage"},
    }
MEDIA_URL = "/media/"
MEDIA_ROOT = env("MEDIA_ROOT") or BASE_DIR / "media"
DATA_UPLOAD_MAX_MEMORY_SIZE = 25 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
# gunicorn runs with umask 007; keep upload folders readable by nginx.
FILE_UPLOAD_PERMISSIONS = 0o644
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o755

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_TIMEOUT = 20
SERVER_EMAIL = env("SERVER_EMAIL", "Jolshiri Abashon <server@jolshiri.local>")
ADMINS = [("Admin", a.strip()) for a in env("DJANGO_ADMINS", "").split(",") if a.strip()]
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Jolshiri Abashon <no-reply@jolshiri.local>")

# One-time codes. In development the code is also shown on screen.
OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
OTP_SHOW_ON_SCREEN = env_bool("OTP_SHOW_ON_SCREEN", DEBUG)

SESSION_COOKIE_HTTPONLY = True
# Unique cookie names, so this site never collides with another project on the same server.
SESSION_COOKIE_NAME = env("SESSION_COOKIE_NAME", "sessionid")
CSRF_COOKIE_NAME = env("CSRF_COOKIE_NAME", "csrftoken")
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
CSRF_COOKIE_HTTPONLY = False
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SECURE_HSTS_SECONDS = int(env("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", False)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Cache: in-memory on a laptop; "redis" or "db" shares typing indicators between server workers.
if env("CACHE_BACKEND", "locmem") == "redis":
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache",
                          "LOCATION": env("REDIS_CACHE_URL", "redis://127.0.0.1:6379/0"),
                          "KEY_PREFIX": env("CACHE_KEY_PREFIX", "jolshiri")}}
elif env("CACHE_BACKEND", "locmem") == "db":
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "django_cache"}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

TRUST_X_REAL_IP = env_bool("TRUST_X_REAL_IP", False)

PLATFORM_NAME = "Jolshiri Abashon"

# Identity and ownership papers are kept outside MEDIA_ROOT and served only
# through a permission-checked view (SRS VER-07).
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT") or BASE_DIR / "private_media")

# Messaging (SRS 5.11). No audio or video calling exists anywhere in the system.
MESSAGING = {
    "VOICE_NOTES": env_bool("MSG_VOICE_NOTES", True),
    "MAX_FILE_MB": int(env("MSG_MAX_FILE_MB", "20")),
    "NEW_CHATS_PER_DAY": int(env("MSG_NEW_CHATS_PER_DAY", "20")),
    "DELETE_FOR_ALL_MINUTES": 60,
    "POLL_SECONDS": 3,
}
NOTIFY_HOOK = env("NOTIFY_HOOK") or None  # dotted path to a function(profile, subject, body, url), e.g. for SMS


# ---------------------------------------------------------------- Jolshiri One assistant (Gemini)
# Keys from separate Google Cloud projects add capacity; keys from one project share one allowance.
GEMINI_API_KEYS = env("GEMINI_API_KEYS") or env("GEMINI_API_KEY") or ""
GEMINI_MODELS = env("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite")
GEMINI_RPM = int(env("GEMINI_RPM", "12"))          # per key, kept under the free tier's limit
GEMINI_RPD = int(env("GEMINI_RPD", "900"))         # per key per day
GEMINI_TIMEOUT = int(env("GEMINI_TIMEOUT", "20"))  # seconds per call
ASSISTANT_MAX_INFLIGHT = int(env("ASSISTANT_MAX_INFLIGHT", "3"))  # Gemini calls running at once
ASSISTANT_WAIT_SECONDS = float(env("ASSISTANT_WAIT_SECONDS", "6"))  # wait for a free slot before using the guide
ASSISTANT_LOCAL_FIRST_AT = float(env("ASSISTANT_LOCAL_FIRST_AT", "0.6"))  # share of the minute's allowance
ASSISTANT_CACHE_HOURS = int(env("ASSISTANT_CACHE_HOURS", "24"))
ASSISTANT_GUEST_PER_HOUR = int(env("ASSISTANT_GUEST_PER_HOUR", "15"))
ASSISTANT_MEMBER_PER_HOUR = int(env("ASSISTANT_MEMBER_PER_HOUR", "40"))
ASSISTANT_STAFF_PER_HOUR = int(env("ASSISTANT_STAFF_PER_HOUR", "120"))
ASSISTANT_IP_PER_HOUR = int(env("ASSISTANT_IP_PER_HOUR", "80"))
