"""Shared Meta (WhatsApp Cloud API / Messenger Platform) helpers: handshake, signature, HTTP."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
from typing import Any

import requests
from django.conf import settings
from django.http import HttpRequest, HttpResponse

from core.env import channel_secret
from messaging.providers.base import SendResult

TIMEOUT = 15


def verify_handshake(request: HttpRequest, account: Any) -> HttpResponse | None:
    """GET hub.mode=subscribe & hub.verify_token → echo hub.challenge, else None (403)."""
    token = channel_secret(account.env_prefix, "VERIFY_TOKEN")
    if (
        token
        and request.GET.get("hub.mode") == "subscribe"
        and hmac.compare_digest(request.GET.get("hub.verify_token", ""), token)
    ):
        return HttpResponse(request.GET.get("hub.challenge", ""), content_type="text/plain")
    return None


def sign(raw_body: bytes, secret: str) -> str:
    """`sha256=<hex>` signature as Meta sends it."""
    return "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()


def verify_signature(raw_body: bytes, headers: Any, account: Any) -> bool:
    """Constant-time check of X-Hub-Signature-256 against the account's app secret."""
    secret = channel_secret(account.env_prefix, "APP_SECRET")
    received = headers.get("X-Hub-Signature-256", "")
    if not secret or not received:
        return False
    return hmac.compare_digest(sign(raw_body, secret), received)


def from_timestamp(value: Any, millis: bool = False) -> dt.datetime:
    """Provider timestamp (seconds or milliseconds) → aware UTC datetime."""
    number = float(value)
    if millis:
        number /= 1000
    return dt.datetime.fromtimestamp(number, tz=dt.UTC)


def graph_post(account: Any, path: str, **kwargs: Any) -> SendResult:
    """POST to the Graph API with the account's access token; map errors to SendResult."""
    token = channel_secret(account.env_prefix, "ACCESS_TOKEN")
    url = f"{settings.META_GRAPH_URL}/{path.lstrip('/')}"
    try:
        response = requests.post(
            url, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT, **kwargs
        )
    except requests.RequestException as exc:
        return SendResult(
            ok=False, error_code="NETWORK", error_message=str(exc)[:200], retryable=True
        )
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.status_code >= 400:
        error = data.get("error", {}) if isinstance(data, dict) else {}
        code = str(error.get("code", response.status_code))
        retryable = response.status_code >= 500 or code in {
            "4",
            "80007",
            "130429",
            "131000",
            "131016",
        }
        return SendResult(
            ok=False,
            error_code=code,
            error_message=str(error.get("message", ""))[:200],
            retryable=retryable,
        )
    message_id = ""
    if isinstance(data, dict):
        if data.get("messages"):
            message_id = data["messages"][0].get("id", "")
        message_id = message_id or data.get("message_id", "") or data.get("id", "")
    return SendResult(ok=True, provider_message_id=message_id)


def graph_get(account: Any, path_or_url: str) -> requests.Response:
    """GET from the Graph API (or a full URL) with the account's token."""
    token = channel_secret(account.env_prefix, "ACCESS_TOKEN")
    url = (
        path_or_url
        if path_or_url.startswith("http")
        else f"{settings.META_GRAPH_URL}/{path_or_url}"
    )
    return requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT)
