"""Per-request (or per-job) context: who is acting, from where. Used by the audit trail."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ActorMeta:
    """Who is acting and from where (IP and user agent are empty for background jobs)."""

    user: Any = None
    ip_address: str | None = None
    user_agent: str = ""


_current: ContextVar[ActorMeta | None] = ContextVar("musafir_actor", default=None)


def current_actor() -> ActorMeta:
    """Return the acting user metadata, or an empty system actor."""
    return _current.get() or ActorMeta()


@contextmanager
def acting_as(user: Any, ip_address: str | None = None, user_agent: str = "") -> Iterator[None]:
    """Run the block as `user` (services called from jobs or tests use this)."""
    token = _current.set(ActorMeta(user=user, ip_address=ip_address, user_agent=user_agent))
    try:
        yield
    finally:
        _current.reset(token)


def client_ip(meta: dict[str, Any]) -> str | None:
    """Return the client IP from a request META dict (first X-Forwarded-For hop when proxied)."""
    forwarded = meta.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return str(forwarded.split(",")[0].strip()) or None
    return meta.get("REMOTE_ADDR") or None
