"""`record()` — the one way to write an audit entry (contracts/services.md audit.services)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.http import HttpRequest
from django.utils.translation import gettext as _

from audit.constants import MASKED_FIELDS, AuditAction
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


def history_entries(
    target: models.Model, hidden: Iterable[str] = (), limit: int = 30
) -> list[dict[str, Any]]:
    """Audit entries of one record shaped for `includes/history_timeline.html`, newest first.

    An edit names the fields that changed (by their label), not the values, so the timeline never
    shows more than the page itself does. Fields in `hidden` (e.g. salary for staff who may not see
    it) are left out, and an edit that touched only hidden fields is left out too.
    """
    titles: dict[str, str] = {
        AuditAction.CREATE: _("Added"),
        AuditAction.UPDATE: _("Edited"),
        AuditAction.DELETE: _("Deleted"),
    }
    labels = {
        f.name: str(f.verbose_name).capitalize()
        for f in type(target)._meta.get_fields()
        if getattr(f, "concrete", False)
    }
    skip = set(hidden)
    entries = []
    for entry in history_for(target)[:limit]:
        text = ""
        if entry.action == AuditAction.UPDATE:
            changed = [labels[n] for n in entry.changes or {} if n in labels and n not in skip]
            if not changed:
                continue
            text = ", ".join(changed)
        entries.append(
            {
                "at": entry.created_at,
                "title": titles.get(entry.action, entry.get_action_display()),
                "text": text,
                "user": entry.actor or _("System"),
            }
        )
    return entries
