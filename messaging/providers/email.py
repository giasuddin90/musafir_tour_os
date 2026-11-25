"""Email sending through Django's email backend (SMTP in production, console in development)."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.mail import EmailMessage

from messaging.providers.base import SendResult


def send_email(to: str, subject: str, body: str) -> SendResult:
    """Send one plain-text email."""
    try:
        EmailMessage(
            subject=subject, body=body, from_email=settings.DEFAULT_FROM_EMAIL, to=[to]
        ).send()
    except Exception as exc:  # SMTP errors are retryable
        return SendResult(ok=False, error_code="SMTP", error_message=str(exc)[:200], retryable=True)
    return SendResult(ok=True, provider_message_id=f"email-{uuid.uuid4().hex}")
