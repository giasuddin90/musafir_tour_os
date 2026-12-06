"""Small helpers that read environment variables (`.env` is loaded in `core/settings.py`)."""

import os

from django.core.exceptions import ImproperlyConfigured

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


def channel_secret(prefix: str, name: str) -> str:
    """Return a channel secret such as `WA_MAIN_ACCESS_TOKEN` (never stored in the database)."""
    return env_str(f"{prefix}_{name}")
