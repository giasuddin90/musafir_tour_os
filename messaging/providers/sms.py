"""SMS providers (research R9). Used only as the fallback for automated WhatsApp messages."""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod

import requests
from django.conf import settings

from messaging.providers.base import SendResult

logger = logging.getLogger(__name__)


class SmsProvider(ABC):
    """Sends one SMS."""

    @abstractmethod
    def send(self, to_e164: str, text: str) -> SendResult:
        """Send `text` to an E.164 number."""


class ConsoleSmsProvider(SmsProvider):
    """Development/test provider: logs a masked number."""

    def send(self, to_e164: str, text: str) -> SendResult:
        """Log and succeed."""
        logger.info("console SMS to ***%s (%d chars)", to_e164[-3:], len(text))
        return SendResult(ok=True, provider_message_id=f"sms-{uuid.uuid4().hex}")


class HttpSmsProvider(SmsProvider):
    """Generic HTTP gateway adapter (URL, API key and sender id from env)."""

    timeout = 10

    def send(self, to_e164: str, text: str) -> SendResult:
        """POST to the gateway; 5xx and network errors are retryable."""
        try:
            response = requests.post(
                settings.SMS_API_URL,
                data={
                    "api_key": settings.SMS_API_KEY,
                    "senderid": settings.SMS_SENDER_ID,
                    "number": to_e164.lstrip("+"),
                    "message": text,
                },
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            return SendResult(
                ok=False, error_code="NETWORK", error_message=str(exc), retryable=True
            )
        if response.status_code >= 500:
            return SendResult(ok=False, error_code=str(response.status_code), retryable=True)
        if response.status_code >= 400:
            return SendResult(
                ok=False, error_code=str(response.status_code), error_message=response.text[:200]
            )
        return SendResult(ok=True, provider_message_id=f"sms-{uuid.uuid4().hex}")
