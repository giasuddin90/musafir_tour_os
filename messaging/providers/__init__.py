"""Provider registry: one interface per kind of outside service (contracts/providers.md)."""

from __future__ import annotations

from django.conf import settings
from django.utils.module_loading import import_string

from messaging.providers.base import InboundChannel, OutboundChannel
from messaging.providers.sms import SmsProvider

INBOUND_CLASSES = {
    "WHATSAPP": "messaging.providers.whatsapp_cloud.WhatsAppCloudChannel",
    "MESSENGER": "messaging.providers.messenger.MessengerChannel",
}
OUTBOUND_CLASSES = INBOUND_CLASSES


def get_inbound(channel: str) -> InboundChannel:
    """The parser/verifier for webhooks of `channel` (always the real Meta parser)."""
    enabled = {c.upper() for c in settings.MESSAGING_INBOUND_CHANNELS}
    if channel not in enabled:
        raise LookupError(f"Inbound channel {channel} is not enabled")
    return import_string(INBOUND_CLASSES[channel])()  # type: ignore[no-any-return]


def get_outbound(channel: str) -> OutboundChannel:
    """The sender for `channel`: console in development/tests, Meta when MESSAGING_PROVIDER=meta."""
    if settings.MESSAGING_PROVIDER == "meta":
        return import_string(OUTBOUND_CLASSES[channel])()  # type: ignore[no-any-return]
    from messaging.providers.console import ConsoleChannel

    return ConsoleChannel(channel)


def get_sms() -> SmsProvider:
    """The SMS provider chosen by `SMS_PROVIDER`."""
    from messaging.providers.sms import ConsoleSmsProvider, HttpSmsProvider

    if settings.SMS_PROVIDER == "http":
        return HttpSmsProvider()
    return ConsoleSmsProvider()
