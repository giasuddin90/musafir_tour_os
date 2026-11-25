"""Console channel for development and tests: logs instead of calling Meta."""

from __future__ import annotations

import logging
import mimetypes
import uuid
from pathlib import Path
from typing import Any

from django.conf import settings

from messaging.providers.base import MediaFile, OutboundChannel, SendResult

logger = logging.getLogger(__name__)
SIMULATED_MEDIA_DIR = "simulated"


def simulated_media_path(media_id: str) -> Path:
    """Where `simulate_inbound` stores media for the console channel to 'download'."""
    safe = "".join(ch for ch in media_id if ch.isalnum() or ch in "-_.")
    return Path(settings.MEDIA_ROOT) / SIMULATED_MEDIA_DIR / safe


class ConsoleChannel(OutboundChannel):
    """Pretends to send; every call succeeds with a fake provider id."""

    def __init__(self, channel: str) -> None:
        self.channel = channel

    def _ok(self, what: str, recipient_id: str) -> SendResult:
        logger.info("console %s %s to ***%s", self.channel, what, recipient_id[-3:])
        return SendResult(ok=True, provider_message_id=f"console-{uuid.uuid4().hex}")

    def send_text(self, account: Any, recipient_id: str, text: str) -> SendResult:
        """Log a text send."""
        return self._ok("text", recipient_id)

    def send_template(
        self, account: Any, recipient_id: str, template_name: str, params: list[str]
    ) -> SendResult:
        """Log a template send; Messenger has no templates."""
        if self.channel == "MESSENGER":
            return SendResult(ok=False, error_code="TEMPLATE_UNSUPPORTED", retryable=False)
        return self._ok(f"template {template_name}", recipient_id)

    def send_media(
        self,
        account: Any,
        recipient_id: str,
        kind: str,
        file: Any,
        filename: str,
        caption: str = "",
    ) -> SendResult:
        """Log a media send."""
        return self._ok(f"media {kind}", recipient_id)

    def fetch_media(self, account: Any, provider_media_id: str) -> MediaFile:
        """Return media stored by `simulate_inbound`, or a 1-pixel PNG placeholder."""
        path = simulated_media_path(provider_media_id)
        if path.exists():
            mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            return MediaFile(content=path.read_bytes(), mime_type=mime, filename=path.name)
        png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
            b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00"
            b"\x00\x00IEND\xaeB`\x82"
        )
        return MediaFile(content=png, mime_type="image/png", filename=f"{provider_media_id}.png")
