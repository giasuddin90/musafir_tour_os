"""Core services: document numbers and notifications (contracts/services.md core.services)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from typing import Any

from django.db import IntegrityError, transaction

from core.constants import DOC_PREFIX
from core.models import DocumentSequence, Notification


def next_document_number(doc_type: str, branch: Any, on: dt.date) -> str:
    """Issue the next gapless number, e.g. `INV-DHK-2026-00031` (row-locked).

    Call inside the transaction that saves the document: if it rolls back, so does the number.
    """
    with transaction.atomic():
        try:
            with transaction.atomic():
                DocumentSequence.objects.get_or_create(
                    doc_type=doc_type, branch=branch, year=on.year
                )
        except IntegrityError:  # another transaction created the row first
            pass
        sequence = DocumentSequence.objects.select_for_update(of=("self",)).get(
            doc_type=doc_type, branch=branch, year=on.year
        )
        sequence.last_number += 1
        sequence.save(update_fields=["last_number", "updated_at"])
    return f"{DOC_PREFIX[doc_type]}-{branch.code}-{on.year}-{sequence.last_number:05d}"


def notify(
    user: Any, kind: str, text: str, url: str = "", dedupe_key: str = ""
) -> Notification | None:
    """Create a notification unless the same unread one (same `dedupe_key`) already exists."""
    if user is None or not getattr(user, "is_active", False):
        return None
    if (
        dedupe_key
        and Notification.objects.filter(user=user, dedupe_key=dedupe_key, is_read=False).exists()
    ):
        return None
    try:
        with transaction.atomic():
            return Notification.objects.create(
                user=user, kind=kind, text=text[:255], url=url[:255], dedupe_key=dedupe_key[:120]
            )
    except IntegrityError:
        return None


def notify_many(
    users: Iterable[Any], kind: str, text: str, url: str = "", dedupe_key: str = ""
) -> int:
    """Notify several users; return how many notifications were created."""
    return sum(1 for user in users if notify(user, kind, text, url, dedupe_key) is not None)


def mark_read(user: Any, pk: int | None = None) -> int:
    """Mark one (or all) of the user's notifications read; return how many changed."""
    qs = Notification.objects.filter(user=user, is_read=False)
    if pk is not None:
        qs = qs.filter(pk=pk)
    return qs.update(is_read=True)
