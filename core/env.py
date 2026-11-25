"""The one place environment variables are read (Constitution I and VI).

`core/settings.py` imports these names; nothing else in the project reads `os.environ`.
"""

import sys
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    environ.Env.read_env(str(_env_file))

TESTING: bool = "pytest" in sys.modules or env.bool("TESTING", default=False)
DEBUG: bool = env.bool("DEBUG", default=False)
SECRET_KEY: str = env.str("SECRET_KEY", default="django-insecure-development-only-key")
ALLOWED_HOSTS: list[str] = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS: list[str] = env.list("CSRF_TRUSTED_ORIGINS", default=[])
DATABASES_DEFAULT = env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")
CACHE_DEFAULT = env.cache("CACHE_URL", default="locmemcache://musafir")
REDIS_URL: str = env.str("REDIS_URL", default="redis://localhost:6379/0")
CELERY_TASK_ALWAYS_EAGER: bool = env.bool("CELERY_TASK_ALWAYS_EAGER", default=TESTING)
EMAIL_CONFIG = env.email("EMAIL_URL", default="consolemail://")
DEFAULT_FROM_EMAIL: str = env.str("DEFAULT_FROM_EMAIL", default="Musafir Tours <noreply@localhost>")
SMS_PROVIDER: str = env.str("SMS_PROVIDER", default="console")
SMS_API_URL: str = env.str("SMS_API_URL", default="")
SMS_API_KEY: str = env.str("SMS_API_KEY", default="")
SMS_SENDER_ID: str = env.str("SMS_SENDER_ID", default="")
MESSAGING_PROVIDER: str = env.str("MESSAGING_PROVIDER", default="console")
MESSAGING_INBOUND_CHANNELS: list[str] = env.list(
    "MESSAGING_INBOUND_CHANNELS", default=["whatsapp", "messenger"]
)
META_GRAPH_URL: str = env.str("META_GRAPH_URL", default="https://graph.facebook.com/v21.0")
SITE_BASE_URL: str = env.str("SITE_BASE_URL", default="http://localhost:8000")
SECURE_SSL_REDIRECT: bool = env.bool("SECURE_SSL_REDIRECT", default=not DEBUG and not TESTING)
LOG_LEVEL: str = env.str("LOG_LEVEL", default="INFO")


def channel_secret(prefix: str, name: str) -> str:
    """Return a channel secret such as `WA_MAIN_ACCESS_TOKEN` (never stored in the database)."""
    return env.str(f"{prefix}_{name}", default="")
