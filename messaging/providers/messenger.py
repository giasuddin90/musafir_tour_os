"""Facebook Messenger Platform channel (contracts/webhooks.md, contracts/providers.md)."""

from __future__ import annotations

import mimetypes
from typing import Any

import requests
from django.http import HttpRequest, HttpResponse

from messaging.constants import LABELS, EventKind, MessageType
from messaging.providers import meta_common
from messaging.providers.base import (
    DeliveryUpdate,
    InboundAttachment,
    InboundChannel,
    InboundMessage,
    MediaFile,
    OutboundChannel,
    ParsedEvent,
    SendResult,
)

ATTACHMENT_TYPES = {
    "image": ("IMAGE", MessageType.IMAGE),
    "file": ("DOCUMENT", MessageType.DOCUMENT),
    "audio": ("AUDIO", MessageType.AUDIO),
    "video": ("VIDEO", MessageType.VIDEO),
}


class MessengerChannel(InboundChannel, OutboundChannel):
    """Parses Messenger webhooks and sends through the Send API."""

    channel = "MESSENGER"

    def verify_handshake(self, request: HttpRequest, account: Any) -> HttpResponse | None:
        """Meta GET verification."""
        return meta_common.verify_handshake(request, account)

    def verify_signature(self, raw_body: bytes, headers: Any, account: Any) -> bool:
        """X-Hub-Signature-256 check."""
        return meta_common.verify_signature(raw_body, headers, account)

    def split_events(self, payload: dict[str, Any]) -> list[ParsedEvent]:
        """Messages, echoes, edits, deliveries and reads."""
        events: list[ParsedEvent] = []
        for entry in payload.get("entry", []):
            for item in entry.get("messaging", []):
                psid = item.get("sender", {}).get("id", "")
                if "message" in item:
                    message = item["message"]
                    if message.get("is_deleted"):
                        events.append(
                            ParsedEvent(EventKind.DELETE, f"{message['mid']}:delete", item)
                        )
                    elif message.get("is_echo"):
                        events.append(ParsedEvent(EventKind.ECHO, message["mid"], item))
                    else:
                        events.append(ParsedEvent(EventKind.MESSAGE, message["mid"], item))
                elif "message_edit" in item:
                    edit = item["message_edit"]
                    events.append(
                        ParsedEvent(
                            EventKind.EDIT, f"{edit['mid']}:edit:{edit.get('num_edit', 1)}", item
                        )
                    )
                elif "delivery" in item:
                    events.append(
                        ParsedEvent(
                            EventKind.STATUS,
                            f"{psid}:delivery:{item['delivery'].get('watermark')}",
                            item,
                        )
                    )
                elif "read" in item:
                    events.append(
                        ParsedEvent(
                            EventKind.STATUS, f"{psid}:read:{item['read'].get('watermark')}", item
                        )
                    )
        return events

    def parse(self, event_payload: dict[str, Any], account: Any) -> list[InboundMessage]:
        """Normalise a stored message / echo / edit / delete."""
        item = event_payload
        sent_at = meta_common.from_timestamp(item.get("timestamp", 0), millis=True)
        if "message_edit" in item:
            edit = item["message_edit"]
            return [
                InboundMessage(
                    self.channel,
                    account.pk,
                    EventKind.EDIT,
                    edit["mid"],
                    item.get("sender", {}).get("id", ""),
                    sent_at,
                    MessageType.TEXT,
                    edit.get("text", ""),
                )
            ]
        message = item["message"]
        is_echo = bool(message.get("is_echo"))
        contact = item.get("recipient" if is_echo else "sender", {}).get("id", "")
        if message.get("is_deleted"):
            return [
                InboundMessage(
                    self.channel, account.pk, EventKind.DELETE, message["mid"], contact, sent_at
                )
            ]
        text = message.get("text", "")
        message_type = MessageType.TEXT
        attachments: list[InboundAttachment] = []
        for att in message.get("attachments", []):
            kind_type = ATTACHMENT_TYPES.get(att.get("type", ""))
            payload = att.get("payload") or {}
            if kind_type and payload.get("url"):
                kind, message_type = kind_type
                if payload.get("sticker_id"):
                    message_type = MessageType.STICKER
                attachments.append(
                    InboundAttachment(
                        kind=kind, url=payload["url"], filename=payload.get("title", "")
                    )
                )
            elif att.get("type") == "location":
                message_type = MessageType.LOCATION
            else:
                message_type = MessageType.UNSUPPORTED
        if not text and not attachments:
            text = LABELS.get(message_type, LABELS[MessageType.UNSUPPORTED])
        return [
            InboundMessage(
                channel=self.channel,
                channel_account_id=account.pk,
                kind=EventKind.ECHO if is_echo else EventKind.MESSAGE,
                provider_message_id=message["mid"],
                sender_id=contact,
                sent_at=sent_at,
                message_type=message_type,
                text=text,
                attachments=attachments,
                reply_to_id=(message.get("reply_to") or {}).get("mid"),
            )
        ]

    def parse_statuses(self, event_payload: dict[str, Any], account: Any) -> list[DeliveryUpdate]:
        """Delivery and read watermarks."""
        item = event_payload
        psid = item.get("sender", {}).get("id", "")
        kind = "delivery" if "delivery" in item else "read"
        watermark = meta_common.from_timestamp(item[kind].get("watermark", 0), millis=True)
        return [
            DeliveryUpdate(
                channel=self.channel,
                channel_account_id=account.pk,
                status="DELIVERED" if kind == "delivery" else "READ",
                at=watermark,
                contact_id=psid,
                watermark=watermark,
            )
        ]

    def send_text(self, account: Any, recipient_id: str, text: str) -> SendResult:
        """Free text inside the 24-hour window."""
        return meta_common.graph_post(
            account,
            "me/messages",
            json={
                "recipient": {"id": recipient_id},
                "messaging_type": "RESPONSE",
                "message": {"text": text},
            },
        )

    def send_template(
        self, account: Any, recipient_id: str, template_name: str, params: list[str]
    ) -> SendResult:
        """Messenger has no templates."""
        return SendResult(ok=False, error_code="TEMPLATE_UNSUPPORTED", retryable=False)

    def send_media(
        self,
        account: Any,
        recipient_id: str,
        kind: str,
        file: Any,
        filename: str,
        caption: str = "",
    ) -> SendResult:
        """Upload and send an image or file attachment."""
        att_type = "image" if kind == "IMAGE" else "file"
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        result = meta_common.graph_post(
            account,
            "me/messages",
            data={
                "recipient": f'{{"id":"{recipient_id}"}}',
                "messaging_type": "RESPONSE",
                "message": f'{{"attachment":{{"type":"{att_type}","payload":{{"is_reusable":false}}}}}}',
            },
            files={"filedata": (filename, file.read(), mime)},
        )
        if result.ok and caption:
            self.send_text(account, recipient_id, caption)
        return result

    def fetch_media(self, account: Any, provider_media_id: str) -> MediaFile:
        """Messenger media arrives as a URL."""
        response = requests.get(provider_media_id, timeout=meta_common.TIMEOUT)
        response.raise_for_status()
        return MediaFile(
            content=response.content,
            mime_type=response.headers.get("Content-Type", ""),
            filename="",
        )
