"""Inbound webhooks (contracts/webhooks.md): verify, store, enqueue, return 200 — no business work."""

from __future__ import annotations

import json
import logging

from django.db import IntegrityError, transaction
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from messaging.constants import EventKind
from messaging.models import ChannelAccount, InboundEvent
from messaging.providers import get_inbound

logger = logging.getLogger(__name__)


def _receive(request: HttpRequest, channel: str, account_id: int) -> HttpResponse:
    account = get_object_or_404(ChannelAccount, pk=account_id, channel=channel, is_active=True)
    try:
        parser = get_inbound(channel)
    except LookupError:
        return HttpResponse(status=404)
    if request.method == "GET":
        response = parser.verify_handshake(request, account)
        return response or HttpResponseForbidden("verification failed")
    raw = request.body
    if not parser.verify_signature(raw, request.headers, account):
        return HttpResponseForbidden("bad signature")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return HttpResponse(status=400)
    from messaging.tasks import process_inbound_event, process_status_event

    for event in parser.split_events(payload):
        try:
            with transaction.atomic():
                stored = InboundEvent.objects.create(
                    channel_account=account,
                    kind=event.kind,
                    provider_event_id=event.provider_event_id,
                    raw_payload=event.payload,
                )
        except IntegrityError:
            continue  # Meta retry: already stored
        task = process_status_event if event.kind == EventKind.STATUS else process_inbound_event
        transaction.on_commit(lambda pk=stored.pk, t=task: t.delay(pk))
    return HttpResponse("ok")


@csrf_exempt
@require_http_methods(["GET", "POST"])
def whatsapp(request: HttpRequest, account_id: int) -> HttpResponse:
    """`/webhooks/whatsapp/<channel_account_id>/`."""
    return _receive(request, "WHATSAPP", account_id)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def messenger(request: HttpRequest, account_id: int) -> HttpResponse:
    """`/webhooks/messenger/<channel_account_id>/`."""
    return _receive(request, "MESSENGER", account_id)
