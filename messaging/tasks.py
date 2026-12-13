"""Celery tasks: thin wrappers around messaging services (research R2)."""

from __future__ import annotations

from typing import Any

from celery import shared_task

from core.features import when_on
from messaging.constants import MAX_SEND_ATTEMPTS


def backoff_seconds(attempt: int) -> int:
    """Exponential back-off: 30 s, 60 s, 120 s, 240 s …"""
    return int(30 * (2 ** max(attempt - 1, 0)))


@shared_task(bind=True, max_retries=MAX_SEND_ATTEMPTS)
def send_outbound_message(self: Any, outbound_id: int) -> str:
    """Deliver one outbound message, retrying retryable errors up to 5 attempts."""
    from messaging.models import OutboundMessage
    from messaging.services import deliver_outbound, mark_outbound_failed

    result = deliver_outbound(outbound_id)
    while result == "RETRY":
        attempts = OutboundMessage.objects.values_list("attempts", flat=True).get(pk=outbound_id)
        if self.request.is_eager:
            result = deliver_outbound(outbound_id)
            continue
        try:
            raise self.retry(countdown=backoff_seconds(attempts))
        except self.MaxRetriesExceededError:  # pragma: no cover - guarded by MAX_SEND_ATTEMPTS
            mark_outbound_failed(OutboundMessage.objects.get(pk=outbound_id))
            return "FAILED"
    return result


@shared_task(bind=True, max_retries=MAX_SEND_ATTEMPTS)
def process_inbound_event(self: Any, event_id: int) -> str:
    """Normalise a stored MESSAGE/ECHO/EDIT/DELETE event and ingest it (FR-015, FR-019a)."""
    from django.utils import timezone

    from crm.services import ingest_inbound_message
    from messaging.constants import EventKind, EventStatus
    from messaging.models import InboundEvent
    from messaging.providers import get_inbound
    from messaging.services import apply_inbound_change

    event = InboundEvent.objects.select_related("channel_account").get(pk=event_id)
    if event.status == EventStatus.PROCESSED:
        return "PROCESSED"
    try:
        parser = get_inbound(event.channel_account.channel)
        for msg in parser.parse(event.raw_payload, event.channel_account):
            if msg.kind == EventKind.MESSAGE:
                ingest_inbound_message(msg)
            else:
                apply_inbound_change(msg)
    except Exception as exc:  # stored for the event list; retried
        InboundEvent.objects.filter(pk=event_id).update(
            status=EventStatus.FAILED, error=str(exc)[:1000]
        )
        if self.request.is_eager:
            raise
        raise self.retry(exc=exc, countdown=backoff_seconds(self.request.retries + 1)) from exc
    InboundEvent.objects.filter(pk=event_id).update(
        status=EventStatus.PROCESSED, processed_at=timezone.now(), error=""
    )
    return "PROCESSED"


@shared_task
def process_status_event(event_id: int) -> str:
    """Apply a delivery status (WhatsApp statuses, Messenger watermarks)."""
    from django.utils import timezone

    from messaging.constants import EventStatus
    from messaging.models import InboundEvent
    from messaging.providers import get_inbound
    from messaging.services import apply_delivery_status

    event = InboundEvent.objects.select_related("channel_account").get(pk=event_id)
    parser = get_inbound(event.channel_account.channel)
    for update in parser.parse_statuses(event.raw_payload, event.channel_account):
        apply_delivery_status(update)
    InboundEvent.objects.filter(pk=event_id).update(
        status=EventStatus.PROCESSED, processed_at=timezone.now()
    )
    return "PROCESSED"


@shared_task(bind=True, max_retries=MAX_SEND_ATTEMPTS)
def download_message_media(self: Any, attachment_id: int) -> str:
    """Download inbound media (retried up to 5 times)."""
    from messaging.constants import DownloadStatus
    from messaging.models import MessageAttachment
    from messaging.services import download_media

    try:
        return download_media(attachment_id)
    except Exception as exc:
        if self.request.is_eager or self.request.retries >= MAX_SEND_ATTEMPTS - 1:
            MessageAttachment.objects.filter(pk=attachment_id).update(
                download_status=DownloadStatus.FAILED
            )
            return "FAILED"
        raise self.retry(exc=exc, countdown=backoff_seconds(self.request.retries + 1)) from exc


@shared_task
@when_on("customers:list")
def send_occasion_greetings() -> int:
    """Daily birthday and anniversary greetings to consenting customers (FR-028)."""
    from messaging.greetings import send_occasion_greetings as run

    return run()


@shared_task
def requeue_stuck_inbound_events() -> int:
    """Re-queue webhook events still PENDING after 2 minutes (their task was lost); safe to repeat."""
    from messaging.services import requeue_stuck_inbound_events as run

    return run()
