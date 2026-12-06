"""The only settings module (Constitution I).

Every value that differs between machines comes from `core/env.py`, which loads `.env`
with python-dotenv. Everything else here is fixed project configuration.
"""

from django.core.exceptions import ImproperlyConfigured

from core import env

# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------
BASE_DIR = env.BASE_DIR
DEBUG = env.DEBUG
TESTING = env.TESTING
SECRET_KEY = env.SECRET_KEY
if not DEBUG and not TESTING and SECRET_KEY.startswith("django-insecure"):
    raise ImproperlyConfigured("Set SECRET_KEY in the environment for non-debug runs.")

ALLOWED_HOSTS = env.ALLOWED_HOSTS
CSRF_TRUSTED_ORIGINS = env.CSRF_TRUSTED_ORIGINS
SITE_BASE_URL = env.SITE_BASE_URL

ROOT_URLCONF = "core.urls"
WSGI_APPLICATION = "core.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Applications and middleware
# ---------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
PROJECT_APPS = [
    "core",
    "users",
    "company",
    "audit",
    "customers",
    "crm",
    "messaging",
    "vendors",
    "sales",
    "finance",
    "hr",
    "operations",
    "reports",
    "investments",
]
INSTALLED_APPS = DJANGO_APPS + PROJECT_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.RequestContextMiddleware",
    "core.middleware.NoIndexMiddleware",
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.app_context",
            ],
        },
    },
]

# ---------------------------------------------------------------------------
# Database and cache
# ---------------------------------------------------------------------------
DATABASES = {"default": {**env.DATABASES_DEFAULT, "ATOMIC_REQUESTS": False}}
CACHES = {"default": env.CACHE_DEFAULT}

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "users.User"
AUTHENTICATION_BACKENDS = ["users.backends.RoleBackend"]
LOGIN_URL = "users:sign-in"
LOGIN_REDIRECT_URL = "core:home"
LOGOUT_REDIRECT_URL = "users:sign-in"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
if TESTING:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# ---------------------------------------------------------------------------
# Internationalisation
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English")]
TIME_ZONE = "Asia/Dhaka"
USE_I18N = True
USE_TZ = True
LOCALE_PATHS = [BASE_DIR / "locale"]

# ---------------------------------------------------------------------------
# Static files and uploads
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
# Uploaded files are private: there is no public MEDIA URL route; permission-checked views serve them.
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 20 * 1024 * 1024

# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
EMAIL_BACKEND = env.EMAIL_CONFIG["EMAIL_BACKEND"]
EMAIL_HOST = env.EMAIL_CONFIG["EMAIL_HOST"]
EMAIL_PORT = env.EMAIL_CONFIG["EMAIL_PORT"]
EMAIL_HOST_USER = env.EMAIL_CONFIG["EMAIL_HOST_USER"]
EMAIL_HOST_PASSWORD = env.EMAIL_CONFIG["EMAIL_HOST_PASSWORD"]
EMAIL_USE_TLS = env.EMAIL_CONFIG["EMAIL_USE_TLS"]
EMAIL_USE_SSL = env.EMAIL_CONFIG["EMAIL_USE_SSL"]
EMAIL_FILE_PATH = env.EMAIL_CONFIG["EMAIL_FILE_PATH"]
DEFAULT_FROM_EMAIL = env.DEFAULT_FROM_EMAIL

# ---------------------------------------------------------------------------
# SMS and messaging channels
# ---------------------------------------------------------------------------
SMS_PROVIDER = env.SMS_PROVIDER
SMS_API_URL = env.SMS_API_URL
SMS_API_KEY = env.SMS_API_KEY
SMS_SENDER_ID = env.SMS_SENDER_ID
MESSAGING_PROVIDER = env.MESSAGING_PROVIDER
MESSAGING_INBOUND_CHANNELS = env.MESSAGING_INBOUND_CHANNELS
META_GRAPH_URL = env.META_GRAPH_URL
SHARE_LINK_MAX_AGE_DAYS = 30

# ---------------------------------------------------------------------------
# Celery
# ---------------------------------------------------------------------------
CELERY_BROKER_URL = env.REDIS_URL
CELERY_RESULT_BACKEND = None
CELERY_TASK_ALWAYS_EAGER = env.CELERY_TASK_ALWAYS_EAGER
CELERY_TASK_EAGER_PROPAGATES = TESTING
CELERY_TIMEZONE = TIME_ZONE
# Redeliver a task if its worker dies mid-run (tasks are idempotent: events and messages are keyed by provider id).
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True

# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
if not DEBUG and not TESTING:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env.SECURE_SSL_REDIRECT
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact_identity": {"()": "core.logging.RedactIdentityFilter"}},
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["redact_identity"],
            "formatter": "plain",
        }
    },
    "root": {"handlers": ["console"], "level": env.LOG_LEVEL},
}
