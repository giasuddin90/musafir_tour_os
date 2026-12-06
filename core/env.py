"""The one place environment variables are read (Constitution I and VI).

`core/settings.py` imports these names; nothing else in the project reads `os.environ`.
A `.env` file in the project root is loaded with python-dotenv; real environment variables win.
"""

import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env", override=False)

_TRUE = {"1", "true", "yes", "on", "y", "t"}
_FALSE = {"0", "false", "no", "off", "n", "f", ""}


def env_str(name: str, default: str = "") -> str:
    """Return a string variable, or `default` when it is unset."""
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    """Return a boolean variable (`true/1/yes/on` or `false/0/no/off`)."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise ImproperlyConfigured(f"{name} must be true or false, not {raw!r}.")


def env_list(name: str, default: list[str]) -> list[str]:
    """Return a comma-separated variable as a list (blank items dropped)."""
    raw = os.environ.get(name)
    if raw is None:
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def _sqlite_name(url: str) -> str:
    """The database file for a `sqlite:///relative` or `sqlite:////absolute` URL."""
    path = url.split("://", 1)[1]
    if path in ("", ":memory:", "/:memory:"):
        return ":memory:"
    name = path[1:] if path.startswith("/") else path
    return name if Path(name).is_absolute() else str(BASE_DIR / name)


def parse_database_url(url: str) -> dict[str, Any]:
    """Turn `DATABASE_URL` into a Django `DATABASES` entry (SQLite or PostgreSQL)."""
    scheme = url.split("://", 1)[0].lower()
    if scheme == "sqlite":
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": _sqlite_name(url)}
    if scheme not in ("postgres", "postgresql", "pgsql", "psql"):
        raise ImproperlyConfigured(f"DATABASE_URL scheme {scheme!r} is not supported.")
    parts = urlsplit(url)
    config: dict[str, Any] = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parts.path.lstrip("/")),
        "USER": unquote(parts.username or ""),
        "PASSWORD": unquote(parts.password or ""),
        "HOST": parts.hostname or "",
        "PORT": str(parts.port or ""),
    }
    options = dict(parse_qsl(parts.query))
    if options:
        config["OPTIONS"] = options
    return config


def parse_cache_url(url: str) -> dict[str, Any]:
    """Turn `CACHE_URL` into a Django `CACHES` entry."""
    scheme = url.split("://", 1)[0].lower()
    rest = url.split("://", 1)[1] if "://" in url else ""
    if scheme == "locmemcache":
        return {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": rest}
    if scheme == "dummycache":
        return {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}
    if scheme == "filecache":
        return {"BACKEND": "django.core.cache.backends.filebased.FileBasedCache", "LOCATION": rest}
    if scheme in ("rediscache", "redis", "rediss"):
        location = url if scheme != "rediscache" else f"redis://{rest}"
        return {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": location}
    raise ImproperlyConfigured(f"CACHE_URL scheme {scheme!r} is not supported.")


_EMAIL_BACKENDS = {
    "consolemail": "django.core.mail.backends.console.EmailBackend",
    "memorymail": "django.core.mail.backends.locmem.EmailBackend",
    "dummymail": "django.core.mail.backends.dummy.EmailBackend",
    "filemail": "django.core.mail.backends.filebased.EmailBackend",
    "smtp": "django.core.mail.backends.smtp.EmailBackend",
    "smtp+tls": "django.core.mail.backends.smtp.EmailBackend",
    "smtp+ssl": "django.core.mail.backends.smtp.EmailBackend",
    "smtps": "django.core.mail.backends.smtp.EmailBackend",
}


def parse_email_url(url: str) -> dict[str, Any]:
    """Turn `EMAIL_URL` into Django `EMAIL_*` settings."""
    scheme = url.split("://", 1)[0].lower()
    if scheme not in _EMAIL_BACKENDS:
        raise ImproperlyConfigured(f"EMAIL_URL scheme {scheme!r} is not supported.")
    config: dict[str, Any] = {
        "EMAIL_BACKEND": _EMAIL_BACKENDS[scheme],
        "EMAIL_HOST": "localhost",
        "EMAIL_PORT": 25,
        "EMAIL_HOST_USER": "",
        "EMAIL_HOST_PASSWORD": "",
        "EMAIL_USE_TLS": False,
        "EMAIL_USE_SSL": False,
        "EMAIL_FILE_PATH": url.split("://", 1)[1] if scheme == "filemail" else None,
    }
    if not scheme.startswith("smtp"):
        return config
    parts = urlsplit(url)
    config.update(
        EMAIL_HOST=parts.hostname or "localhost",
        EMAIL_PORT=parts.port or 25,
        EMAIL_HOST_USER=unquote(parts.username or ""),
        EMAIL_HOST_PASSWORD=unquote(parts.password or ""),
        EMAIL_USE_TLS=scheme == "smtp+tls",
        EMAIL_USE_SSL=scheme in ("smtp+ssl", "smtps"),
    )
    return config


TESTING: bool = "pytest" in sys.modules or env_bool("TESTING", default=False)
DEBUG: bool = env_bool("DEBUG", default=False)
SECRET_KEY: str = env_str("SECRET_KEY", default="django-insecure-development-only-key")
ALLOWED_HOSTS: list[str] = env_list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS: list[str] = env_list("CSRF_TRUSTED_ORIGINS", default=[])
DATABASES_DEFAULT = parse_database_url(
    env_str("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")
)
CACHE_DEFAULT = parse_cache_url(env_str("CACHE_URL", default="locmemcache://musafir"))
REDIS_URL: str = env_str("REDIS_URL", default="redis://localhost:6379/0")
CELERY_TASK_ALWAYS_EAGER: bool = env_bool("CELERY_TASK_ALWAYS_EAGER", default=TESTING)
EMAIL_CONFIG = parse_email_url(env_str("EMAIL_URL", default="consolemail://"))
DEFAULT_FROM_EMAIL: str = env_str("DEFAULT_FROM_EMAIL", default="Musafir Tours <noreply@localhost>")
SMS_PROVIDER: str = env_str("SMS_PROVIDER", default="console")
SMS_API_URL: str = env_str("SMS_API_URL", default="")
SMS_API_KEY: str = env_str("SMS_API_KEY", default="")
SMS_SENDER_ID: str = env_str("SMS_SENDER_ID", default="")
MESSAGING_PROVIDER: str = env_str("MESSAGING_PROVIDER", default="console")
MESSAGING_INBOUND_CHANNELS: list[str] = env_list(
    "MESSAGING_INBOUND_CHANNELS", default=["whatsapp", "messenger"]
)
META_GRAPH_URL: str = env_str("META_GRAPH_URL", default="https://graph.facebook.com/v21.0")
SITE_BASE_URL: str = env_str("SITE_BASE_URL", default="http://localhost:8000")
SECURE_SSL_REDIRECT: bool = env_bool("SECURE_SSL_REDIRECT", default=not DEBUG and not TESTING)
LOG_LEVEL: str = env_str("LOG_LEVEL", default="INFO")


def channel_secret(prefix: str, name: str) -> str:
    """Return a channel secret such as `WA_MAIN_ACCESS_TOKEN` (never stored in the database)."""
    return env_str(f"{prefix}_{name}", default="")
