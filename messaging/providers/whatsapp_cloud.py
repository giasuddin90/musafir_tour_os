"""WhatsApp Business Cloud API channel (contracts/webhooks.md, contracts/providers.md)."""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest, HttpResponse

from customers.normalise import normalise_phone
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

MEDIA_TYPES = {
    "image": "IMAGE",
    "document": "DOCUMENT",
    "audio": "AUDIO",
    "video": "VIDEO",
    "sticker": "IMAGE",
}
TYPE_MAP = {
    "text": MessageType.TEXT,
    "image": MessageType.IMAGE,
    "document": MessageType.DOCUMENT,
    "audio": MessageType.AUDIO,
    "voice": MessageType.AUDIO,
    "video": MessageType.VIDEO,
    "sticker": MessageType.STICKER,
    "location": MessageType.LOCATION,
    "contacts": MessageType.CONTACT,
    "reaction": MessageType.REACTION,
    "button": MessageType.TEXT,
    "interactive": MessageType.TEXT,
}
STATUS_MAP = {"sent": "SENT", "delivered": "DELIVERED", "read": "READ", "failed": "FAILED"}


class WhatsAppCloudChannel(InboundChannel, OutboundChannel):
    """Parses WhatsApp webhooks and sends through the Cloud API."""

    channel = "WHATSAPP"

    # ---------------------------------------------------------------- inbound
    def verify_handshake(self, request: HttpRequest, account: Any) -> HttpResponse | None:
        """Meta GET verification."""
        return meta_common.verify_handshake(request, account)

    def verify_signature(self, raw_body: bytes, headers: Any, account: Any) -> bool:
        """X-Hub-Signature-256 check."""
        return meta_common.verify_signature(raw_body, headers, account)

    def split_events(self, payload: dict[str, Any]) -> list[ParsedEvent]:
        """One event per message and per status."""
        events: list[ParsedEvent] = []
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                contacts = value.get("contacts", [])
                for message in value.get("messages", []):
                    events.append(
                        ParsedEvent(
                            EventKind.MESSAGE,
                            message["id"],
                            {"message": message, "contacts": contacts},
                        )
                    )
                for status in value.get("statuses", []):
                    events.append(
                        ParsedEvent(
                            EventKind.STATUS,
                            f"{status['id']}:{status['status']}",
                            {"status": status},
                        )
                    )
        return events

    def parse(self, event_payload: dict[str, Any], account: Any) -> list[InboundMessage]:
        """Normalise one stored WhatsApp message."""
        message = event_payload["message"]
        contacts = {c.get("wa_id"): c for c in event_payload.get("contacts", [])}
        sender = message.get("from", "")
        name = contacts.get(sender, {}).get("profile", {}).get("name", "")
        wa_type = message.get("type", "unsupported")
        message_type = TYPE_MAP.get(wa_type, MessageType.UNSUPPORTED)
        text = ""
        attachments: list[InboundAttachment] = []
        if wa_type == "text":
            text = message.get("text", {}).get("body", "")
        elif wa_type == "button":
            text = message.get("button", {}).get("text", "")
        elif wa_type == "interactive":
            reply = message.get("interactive", {})
            text = (reply.get("button_reply") or reply.get("list_reply") or {}).get("title", "")
        elif wa_type in ("image", "document", "audio", "voice", "video"):
            media = message.get(wa_type, {})
            text = media.get("caption", "")
            attachments.append(
                InboundAttachment(
                    kind=MEDIA_TYPES.get(wa_type, "AUDIO"),
                    provider_media_id=media.get("id", ""),
                    mime_type=media.get("mime_type", ""),
                    filename=media.get("filename", ""),
                    caption=media.get("caption", ""),
                )
            )
        else:
            text = LABELS.get(message_type, LABELS[MessageType.UNSUPPORTED])
            if wa_type == "location":
                loc = message.get("location", {})
                if loc.get("name") or loc.get("address"):
                    text += f": {loc.get('name', '')} {loc.get('address', '')}".rstrip()
        return [
            InboundMessage(
                channel=self.channel,
                channel_account_id=account.pk,
                kind=EventKind.MESSAGE,
                provider_message_id=message["id"],
                sender_id=sender,
                sender_phone=normalise_phone("+" + sender) if sender else None,
                sender_name=name,
                sent_at=meta_common.from_timestamp(message.get("timestamp", 0)),
                message_type=message_type,
                text=text,
                attachments=attachments,
                reply_to_id=message.get("context", {}).get("id"),
            )
        ]

    def parse_statuses(self, event_payload: dict[str, Any], account: Any) -> list[DeliveryUpdate]:
        """Normalise one stored status callback."""
        status = event_payload["status"]
        errors = status.get("errors") or [{}]
        return [
            DeliveryUpdate(
                channel=self.channel,
                channel_account_id=account.pk,
                status=STATUS_MAP.get(status.get("status", ""), "SENT"),
                at=meta_common.from_timestamp(status.get("timestamp", 0)),
                provider_message_id=status.get("id"),
                error_code=str(errors[0].get("code")) if errors[0].get("code") else None,
                error_title=errors[0].get("title") or errors[0].get("message"),
            )
        ]

    # ---------------------------------------------------------------- outbound
    def _messages(self, account: Any, body: dict[str, Any]) -> SendResult:
        return meta_common.graph_post(
            account,
            f"{account.external_id}/messages",
            json={"messaging_product": "whatsapp", **body},
        )

    def send_text(self, account: Any, recipient_id: str, text: str) -> SendResult:
        """Free-form text inside the 24-hour window."""
        return self._messages(account, {"to": recipient_id, "type": "text", "text": {"body": text}})

    def send_template(
        self, account: Any, recipient_id: str, template_name: str, params: list[str]
    ) -> SendResult:
        """Approved template in English."""
        components = (
            [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}]
            if params
            else []
        )
        return self._messages(
            account,
            {
                "to": recipient_id,
                "type": "template",
                "template": {
                    "name": template_name,
                    "language": {"code": "en"},
                    "components": components,
                },
            },
        )

    def send_media(
        self,
        account: Any,
        recipient_id: str,
        kind: str,
        file: Any,
        filename: str,
        caption: str = "",
    ) -> SendResult:
        """Upload the file, then send it as an image or document."""
        upload = meta_common.graph_post(
            account,
            f"{account.external_id}/media",
            data={"messaging_product": "whatsapp"},
            files={"file": (filename, file.read())},
        )
        if not upload.ok:
            return upload
        media_type = "image" if kind == "IMAGE" else "document"
        media: dict[str, Any] = {"id": upload.provider_message_id}
        if caption:
            media["caption"] = caption
        if media_type == "document":
            media["filename"] = filename
        return self._messages(account, {"to": recipient_id, "type": media_type, media_type: media})

    def fetch_media(self, account: Any, provider_media_id: str) -> MediaFile:
        """Look up the media URL, then download it."""
        info = meta_common.graph_get(account, provider_media_id)
        info.raise_for_status()
        data = info.json()
        content = meta_common.graph_get(account, data["url"])
        content.raise_for_status()
        return MediaFile(content=content.content, mime_type=data.get("mime_type", ""), filename="")
