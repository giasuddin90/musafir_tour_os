"""Abstract provider interfaces and the normalised message shapes (contracts/providers.md, webhooks.md)."""

from __future__ import annotations

import datetime as dt
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from django.http import HttpRequest, HttpResponse

from messaging.constants import REPLY_WINDOW_HOURS


@dataclass(frozen=True)
class SendResult:
    """Outcome of one provider call."""

    ok: bool
    provider_message_id: str | None = None
    error_code: str | None = None
    error_message: str = ""
    retryable: bool = False


@dataclass(frozen=True)
class InboundAttachment:
    """Media attached to an inbound message."""

    kind: str
    provider_media_id: str = ""
    url: str = ""
    mime_type: str = ""
    filename: str = ""
    caption: str = ""
    size_bytes: int | None = None


@dataclass(frozen=True)
class InboundMessage:
    """Channel-neutral inbound message (webhooks.md Normalised message)."""

    channel: str
    channel_account_id: int
    kind: str
    provider_message_id: str
    sender_id: str
    sent_at: dt.datetime
    message_type: str = "TEXT"
    text: str = ""
    sender_phone: str | None = None
    sender_name: str = ""
    attachments: list[InboundAttachment] = field(default_factory=list)
    reply_to_id: str | None = None


@dataclass(frozen=True)
class DeliveryUpdate:
    """Channel-neutral delivery status (webhooks.md DeliveryStatus)."""

    channel: str
    channel_account_id: int
    status: str
    at: dt.datetime
    provider_message_id: str | None = None
    contact_id: str | None = None
    watermark: dt.datetime | None = None
    error_code: str | None = None
    error_title: str | None = None


@dataclass(frozen=True)
class MediaFile:
    """Downloaded media."""

    content: bytes
    mime_type: str
    filename: str


@dataclass(frozen=True)
class ParsedEvent:
    """One webhook item ready to store as an `InboundEvent`."""

    kind: str
    provider_event_id: str
    payload: dict[str, Any]


class InboundChannel(ABC):
    """Verifies and parses webhooks for one channel."""

    channel: str = ""

    @abstractmethod
    def verify_handshake(self, request: HttpRequest, account: Any) -> HttpResponse | None:
        """Answer Meta's GET verification; None when the token is wrong."""

    @abstractmethod
    def verify_signature(self, raw_body: bytes, headers: Any, account: Any) -> bool:
        """Check `X-Hub-Signature-256` against the raw body."""

    @abstractmethod
    def split_events(self, payload: dict[str, Any]) -> list[ParsedEvent]:
        """Split a webhook body into storable events with unique ids."""

    @abstractmethod
    def parse(self, event_payload: dict[str, Any], account: Any) -> list[InboundMessage]:
        """Normalise a stored MESSAGE / ECHO / EDIT / DELETE event."""

    @abstractmethod
    def parse_statuses(self, event_payload: dict[str, Any], account: Any) -> list[DeliveryUpdate]:
        """Normalise a stored STATUS event."""


class OutboundChannel(ABC):
    """Sends messages on one channel."""

    channel: str = ""

    def window_ends_at(self, last_inbound_at: dt.datetime | None) -> dt.datetime | None:
        """Free-reply window end: last inbound message + 24 hours."""
        if last_inbound_at is None:
            return None
        return last_inbound_at + dt.timedelta(hours=REPLY_WINDOW_HOURS)

    def can_send_free_form(self, last_inbound_at: dt.datetime | None, now: dt.datetime) -> bool:
        """True inside the 24-hour window."""
        ends = self.window_ends_at(last_inbound_at)
        return ends is not None and now < ends

    @abstractmethod
    def send_text(self, account: Any, recipient_id: str, text: str) -> SendResult:
        """Send free-form text (inside the window)."""

    @abstractmethod
    def send_template(
        self, account: Any, recipient_id: str, template_name: str, params: list[str]
    ) -> SendResult:
        """Send an approved template (English)."""

    @abstractmethod
    def send_media(
        self,
        account: Any,
        recipient_id: str,
        kind: str,
        file: Any,
        filename: str,
        caption: str = "",
    ) -> SendResult:
        """Upload and send an image or document."""

    @abstractmethod
    def fetch_media(self, account: Any, provider_media_id: str) -> MediaFile:
        """Download inbound media."""
