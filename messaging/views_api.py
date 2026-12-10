"""Conversations inbox JSON (contracts/ajax.md Conversations inbox)."""

from __future__ import annotations

import datetime as dt

import json
from typing import Any

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_POST

from core.exceptions import DomainError
from core.mixins import json_error
from messaging import services
from messaging.models import Conversation, Interaction
from messaging.views_inbox import inbox_filters


def message_json(m: Interaction) -> dict[str, Any]:
    """One message in the shared shape (never passport/NID: only what staff typed or received)."""
    if m.direction == "INBOUND":
        author = "Customer"
    elif m.author_id:
        author = str(m.author)
    elif m.direction == "OUTBOUND":
        author = "Sent outside the system"
    else:
        author = "System"
    outbound = getattr(m, "outbound", None)
    return {
        "id": m.pk,
        "direction": m.direction,
        "type": m.message_type or "TEXT",
        "channel": m.channel,
        "internal": m.channel == "NOTE",
        "body": m.body,
        "author": author,
        "at": m.occurred_at.isoformat(),
        "status": m.delivery_status or None,
        "error": (
            (outbound.last_error or None)
            if outbound is not None and m.delivery_status == "FAILED"
            else None
        ),
        "edited": m.edited_at is not None,
        "deleted_by_customer": m.deleted_by_customer_at is not None,
        "attachments": [
            {
                "id": a.pk,
                "kind": a.kind,
                "name": a.original_name or a.get_kind_display(),
                "url": (
                    reverse("messaging:attachment", args=[m.conversation_id, a.pk])
                    if a.file and m.conversation_id
                    else None
                ),
                "saved": a.saved_document_id is not None,
            }
            for a in m.attachments.all()
        ],
    }


def _scoped(request: HttpRequest, pk: Any) -> Conversation | None:
    return (
        Conversation.objects.visible_to(request.user)
        .select_related("customer", "channel_account")
        .filter(pk=pk)
        .first()
    )


@login_required
@require_GET
def inbox_poll(request: HttpRequest) -> JsonResponse:
    """GET `/api/inbox/` — changed conversations + unread total."""
    if not request.user.has_perm("messaging.view_conversation"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    filters = inbox_filters(request.GET)
    since = parse_datetime(request.GET.get("since", "") or "")
    if since:
        filters["since"] = since
    page = services.inbox(request.user, filters, 1)
    from django.contrib.auth import get_user_model

    owner_ids = {c.derived_owner_id for c in page.object_list if c.derived_owner_id}
    owners = {u.pk: u for u in get_user_model().objects.filter(pk__in=owner_ids)}
    rows = []
    for c in page.object_list:
        owner_user = owners.get(c.derived_owner_id)
        owner = {"id": owner_user.pk, "name": str(owner_user)} if owner_user else None
        rows.append(
            {
                "id": str(c.pk),
                "channel": c.channel_account.channel,
                "contact_name": c.display_name,
                "contact_phone": c.customer.primary_phone if c.customer_id else "",
                "last_message": (c.last_message_preview or "")[:120],
                "last_message_at": c.last_message_at.isoformat() if c.last_message_at else None,
                "unread": c.unread_count,
                "owner": owner,
                "lead_stage": c.lead_stage,
                "window_open": services.window_open(c.last_inbound_at),
                "url": reverse("messaging:conversation", args=[c.pk]),
            }
        )
    return JsonResponse(
        {
            "ok": True,
            "now": timezone.now().isoformat(),
            "unread_total": services.unread_total(request.user),
            "conversations": rows,
        }
    )


@login_required
@require_GET
def conversation_poll(request: HttpRequest, pk: Any) -> JsonResponse:
    """GET `/api/inbox/<uuid>/messages/?after=&status_since=`."""
    if not request.user.has_perm("messaging.view_conversation"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    conversation = _scoped(request, pk)
    if conversation is None:
        return json_error("NOT_FOUND", "Conversation not found.", 404)
    after = request.GET.get("after", "")
    new = services.conversation_messages(
        conversation, request.user, after_id=int(after) if after.isdigit() else 0
    )
    if not after.isdigit():
        new = services.conversation_messages(conversation, request.user)
    status_since = parse_datetime(request.GET.get("status_since", "") or "")
    statuses = []
    if status_since:
        changed = Interaction.objects.filter(
            conversation=conversation, direction="OUTBOUND", updated_at__gt=status_since
        ).select_related("outbound")
        statuses = [
            {
                "id": m.pk,
                "status": m.delivery_status or None,
                "error": (
                    (m.outbound.last_error or None)
                    if m.delivery_status == "FAILED" and hasattr(m, "outbound")
                    else None
                ),
            }
            for m in changed
        ]
    if any(m.direction == "INBOUND" for m in new) or not after:
        services.mark_read(conversation, request.user)
    last_inbound = services.conversation_last_inbound(conversation)
    ends = last_inbound + dt.timedelta(hours=24) if last_inbound else None
    return JsonResponse(
        {
            "ok": True,
            "now": timezone.now().isoformat(),
            "messages": [message_json(m) for m in new],
            "statuses": statuses,
            "window": {
                "open": services.window_open(last_inbound),
                "ends_at": ends.isoformat() if ends else None,
            },
            "presence": services.presence(conversation, exclude=request.user),
        }
    )


def _payload(request: HttpRequest) -> dict[str, Any]:
    if request.content_type == "application/json":
        try:
            data: dict[str, Any] = json.loads(request.body or b"{}")
            return data
        except json.JSONDecodeError:
            return {}
    return request.POST.dict()


@login_required
@require_POST
def conversation_reply(request: HttpRequest, pk: Any) -> JsonResponse:
    """POST `/api/inbox/<uuid>/reply/` (JSON or multipart)."""
    if not request.user.has_perm("messaging.add_interaction"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    conversation = _scoped(request, pk)
    if conversation is None:
        return json_error("NOT_FOUND", "Conversation not found.", 404)
    data = _payload(request)
    try:
        interaction = services.reply_in_conversation(
            conversation,
            request.user,
            text=str(data.get("text", "")),
            file=request.FILES.get("file"),
            template_key=data.get("template_key") or None,
            template_params=data.get("params"),
        )
    except DomainError as err:
        return JsonResponse({"ok": False, **err.as_dict()}, status=err.status_code)
    interaction.refresh_from_db()
    return JsonResponse({"ok": True, "message": message_json(interaction)}, status=201)


@login_required
@require_POST
def conversation_retry(request: HttpRequest, pk: Any, message_id: int) -> JsonResponse:
    """POST `/api/inbox/<uuid>/messages/<id>/retry/`."""
    if not request.user.has_perm("messaging.add_interaction"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    conversation = _scoped(request, pk)
    interaction = (
        Interaction.objects.filter(pk=message_id, conversation=conversation).first()
        if conversation
        else None
    )
    if interaction is None:
        return json_error("NOT_FOUND", "Message not found.", 404)
    try:
        services.retry_reply(interaction, request.user)
    except DomainError as err:
        return JsonResponse({"ok": False, **err.as_dict()}, status=err.status_code)
    interaction.refresh_from_db()
    return JsonResponse({"ok": True, "message": message_json(interaction)})


@login_required
@require_POST
def conversation_presence(request: HttpRequest, pk: Any) -> JsonResponse:
    """POST `/api/inbox/<uuid>/presence/` — 30-second cache key only."""
    if not request.user.has_perm("messaging.view_conversation"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    conversation = _scoped(request, pk)
    if conversation is None:
        return json_error("NOT_FOUND", "Conversation not found.", 404)
    services.set_presence(conversation, request.user, bool(_payload(request).get("typing")))
    return JsonResponse({"ok": True})


@login_required
@require_POST
def conversation_take(request: HttpRequest, pk: Any) -> JsonResponse:
    """POST `/api/inbox/<uuid>/take/`."""
    from crm.services import take_conversation

    if not request.user.has_perm("messaging.view_unassigned_conversation"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    conversation = _scoped(request, pk)
    if conversation is None:
        return json_error("NOT_FOUND", "Conversation not found.", 404)
    try:
        take_conversation(conversation, request.user)
    except DomainError as err:
        return JsonResponse({"ok": False, **err.as_dict()}, status=err.status_code)
    return JsonResponse({"ok": True, "owner": {"id": request.user.pk, "name": str(request.user)}})
