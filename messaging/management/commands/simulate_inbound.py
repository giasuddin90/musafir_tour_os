"""`simulate_inbound` — post a Meta-shaped, correctly signed webhook to this site (quickstart 2.1, 2.12–2.21)."""

from __future__ import annotations

import json
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.test import Client
from django.utils.dateparse import parse_datetime

from core.env import channel_secret
from messaging.models import ChannelAccount
from messaging.providers.console import simulated_media_path
from messaging.providers.meta_common import sign


class Command(BaseCommand):
    """Simulate WhatsApp or Messenger webhooks for local testing (console providers)."""

    help = "Send a signed fake WhatsApp/Messenger webhook through the real webhook view."

    def add_arguments(self, parser: Any) -> None:
        """Options."""
        parser.add_argument("channel", choices=["whatsapp", "messenger"])
        parser.add_argument(
            "--from",
            dest="sender",
            default="+8801711000001",
            help="Phone (WhatsApp) or PSID (Messenger)",
        )
        parser.add_argument("--name", default="Rahim Uddin")
        parser.add_argument("--text", default="")
        parser.add_argument("--image", default="")
        parser.add_argument("--document", default="")
        parser.add_argument("--status", choices=["sent", "delivered", "read", "failed"])
        parser.add_argument("--message-id", default="")
        parser.add_argument(
            "--echo", action="store_true", help="Messenger: reply typed in Meta Business Suite"
        )
        parser.add_argument(
            "--edit", action="store_true", help="Messenger: customer edits --message-id"
        )
        parser.add_argument(
            "--delete", action="store_true", help="Messenger: customer unsends --message-id"
        )
        parser.add_argument(
            "--sent-at", default="", help="ISO time the sender sent it (out-of-order tests)"
        )
        parser.add_argument(
            "--account", type=int, default=0, help="Channel account id (default: first active)"
        )

    def handle(self, *args: Any, **o: Any) -> None:
        """Build, sign and post the payload."""
        channel = o["channel"].upper()
        account = (
            ChannelAccount.objects.filter(pk=o["account"]).first()
            if o["account"]
            else ChannelAccount.objects.filter(channel=channel, is_active=True).first()
        )
        if account is None:
            raise CommandError(
                f"No active {channel} channel account. Add one in Settings → Channels."
            )
        secret = channel_secret(account.env_prefix, "APP_SECRET")
        if not secret:
            raise CommandError(f"Set {account.env_prefix}_APP_SECRET in .env first.")
        sent = parse_datetime(o["sent_at"]) if o["sent_at"] else None
        ts = int((sent.timestamp() if sent else time.time()))
        message_id = o["message_id"] or f"sim.{uuid.uuid4().hex}"
        if channel == "WHATSAPP":
            payload = self._whatsapp(account, o, ts, message_id)
        else:
            payload = self._messenger(account, o, ts, message_id)
        body = json.dumps(payload).encode()
        client = Client(HTTP_HOST="localhost")
        response = client.post(
            f"/webhooks/{o['channel']}/{account.pk}/",
            data=body,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=sign(body, secret),
        )
        self.stdout.write(
            f"{response.status_code} {response.content.decode()[:80]} (message id {message_id})"
        )

    def _media(self, path: str) -> tuple[str, str]:
        source = Path(path)
        if not source.exists():
            raise CommandError(f"File not found: {path}")
        media_id = f"sim-media-{uuid.uuid4().hex}{source.suffix.lower()}"
        target = simulated_media_path(media_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        return media_id, source.name

    def _whatsapp(
        self, account: ChannelAccount, o: dict[str, Any], ts: int, message_id: str
    ) -> dict[str, Any]:
        wa_id = o["sender"].lstrip("+")
        value: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "metadata": {"phone_number_id": account.external_id},
        }
        if o["status"]:
            status: dict[str, Any] = {
                "id": o["message_id"],
                "status": o["status"],
                "timestamp": str(ts),
                "recipient_id": wa_id,
            }
            if o["status"] == "failed":
                status["errors"] = [{"code": 131026, "title": "Message undeliverable"}]
            value["statuses"] = [status]
        else:
            message: dict[str, Any] = {"from": wa_id, "id": message_id, "timestamp": str(ts)}
            if o["image"]:
                media_id, name = self._media(o["image"])
                message.update(
                    {
                        "type": "image",
                        "image": {"id": media_id, "mime_type": "image/jpeg", "caption": o["text"]},
                    }
                )
            elif o["document"]:
                media_id, name = self._media(o["document"])
                message.update(
                    {
                        "type": "document",
                        "document": {
                            "id": media_id,
                            "filename": name,
                            "mime_type": "application/pdf",
                        },
                    }
                )
            else:
                message.update({"type": "text", "text": {"body": o["text"] or "Hello"}})
            value["contacts"] = [{"profile": {"name": o["name"]}, "wa_id": wa_id}]
            value["messages"] = [message]
        return {
            "object": "whatsapp_business_account",
            "entry": [{"id": "sim", "changes": [{"field": "messages", "value": value}]}],
        }

    def _messenger(
        self, account: ChannelAccount, o: dict[str, Any], ts: int, message_id: str
    ) -> dict[str, Any]:
        psid = o["sender"].lstrip("+")
        page = account.external_id or "page"
        ms = ts * 1000
        if o["status"]:
            kind = "read" if o["status"] == "read" else "delivery"
            item: dict[str, Any] = {
                "sender": {"id": psid},
                "recipient": {"id": page},
                "timestamp": ms,
                kind: {"watermark": ms},
            }
        elif o["edit"]:
            item = {
                "sender": {"id": psid},
                "recipient": {"id": page},
                "timestamp": ms,
                "message_edit": {"mid": o["message_id"], "text": o["text"], "num_edit": 1},
            }
        elif o["delete"]:
            item = {
                "sender": {"id": psid},
                "recipient": {"id": page},
                "timestamp": ms,
                "message": {"mid": o["message_id"], "is_deleted": True},
            }
        elif o["echo"]:
            item = {
                "sender": {"id": page},
                "recipient": {"id": psid},
                "timestamp": ms,
                "message": {
                    "mid": message_id,
                    "is_echo": True,
                    "text": o["text"] or "Reply from Business Suite",
                },
            }
        else:
            message: dict[str, Any] = {"mid": message_id, "text": o["text"] or "Hello"}
            if o["image"]:
                media_id, _name = self._media(o["image"])
                message = {
                    "mid": message_id,
                    "attachments": [{"type": "image", "payload": {"url": media_id}}],
                }
            item = {
                "sender": {"id": psid},
                "recipient": {"id": page},
                "timestamp": ms,
                "message": message,
            }
        return {"object": "page", "entry": [{"id": page, "time": ms, "messaging": [item]}]}
