"""`record()` — the one way to write an audit entry (contracts/services.md audit.services)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.http import HttpRequest

from audit.constants import MASKED_FIELDS
from audit.models import AuditEntry
from core.context import client_ip, current_actor
from core.logging import redact


def mask(value: Any) -> str:
    """Hide all but the last two characters of a sensitive value."""
    text = "" if value is None else str(value)
    return "" if not text else "•" * max(len(text) - 2, 1) + text[-2:]


def to_jsonable(value: Any) -> Any:
    """Convert model values to JSON-safe primitives."""
    if isinstance(value, (Decimal, uuid.UUID)):
        return str(value)
    if isinstance(value, (dt.date, dt.datetime, dt.time)):
        return value.isoformat()
    if isinstance(value, models.fields.files.FieldFile):
        return value.name or ""
    if isinstance(value, (list, dict, str, int, float, bool)) or value is None:
        return value
    return str(value)


def clean_changes(changes: dict[str, Any] | None) -> dict[str, Any]:
    """Mask sensitive fields and make every value JSON-safe."""
    cleaned: dict[str, Any] = {}
    for field, value in (changes or {}).items():
        if field in MASKED_FIELDS:
            if isinstance(value, (list, tuple)):
                cleaned[field] = [mask(v) for v in value]
            else:
                cleaned[field] = mask(value)
        elif isinstance(value, (list, tuple)):
            cleaned[field] = [to_jsonable(v) for v in value]
        else:
            cleaned[field] = to_jsonable(value)
    return cleaned


def record(
    actor: Any,
    action: str,
    target: Any = None,
    changes: dict[str, Any] | None = None,
    request: HttpRequest | None = None,
) -> AuditEntry:
    """Append an audit entry. `actor` defaults to the current request or job actor."""
    meta = current_actor()
    if actor is None:
        actor = meta.user
    ip = meta.ip_address
    agent = meta.user_agent
    if request is not None:
        ip = client_ip(request.META)
        agent = request.META.get("HTTP_USER_AGENT", "")[:255]
    content_type = None
    object_id = ""
    object_repr = ""
    if isinstance(target, models.Model):
        content_type = ContentType.objects.get_for_model(target)
        object_id = str(target.pk)
        object_repr = redact(str(target))[:255]
    elif target is not None:
        object_repr = redact(str(target))[:255]
    return AuditEntry.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        action=action,
        content_type=content_type,
        object_id=object_id,
        object_repr=object_repr,
        changes=clean_changes(changes),
        ip_address=ip,
        user_agent=agent,
    )


def history_for(target: models.Model) -> models.QuerySet[AuditEntry]:
    """Audit entries of one record, newest first."""
    content_type = ContentType.objects.get_for_model(type(target))
    return AuditEntry.objects.filter(
        content_type=content_type, object_id=str(target.pk)
    ).select_related("actor")
