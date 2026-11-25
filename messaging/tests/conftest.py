"""Helpers for webhook tests: load recorded Meta payloads and post them signed like Meta."""

import copy
import json
from pathlib import Path

import pytest

from messaging.providers.meta_common import sign

FIXTURES = Path(__file__).parent / "fixtures" / "meta"


def load(name: str, **replace: str) -> dict:
    text = (FIXTURES / f"{name}.json").read_text()
    for key, value in replace.items():
        text = text.replace(key, value)
    return json.loads(text)


@pytest.fixture
def meta_env(monkeypatch):
    for prefix in ("WA_MAIN", "FB_MAIN"):
        monkeypatch.setenv(f"{prefix}_APP_SECRET", f"{prefix.lower()}-secret")
        monkeypatch.setenv(f"{prefix}_VERIFY_TOKEN", "verify-me")
        monkeypatch.setenv(f"{prefix}_ACCESS_TOKEN", "token")
    from core import env

    monkeypatch.setattr(
        env,
        "channel_secret",
        lambda prefix, name: {
            "APP_SECRET": f"{prefix.lower()}-secret",
            "VERIFY_TOKEN": "verify-me",
            "ACCESS_TOKEN": "token",
        }[name],
    )
    import messaging.providers.meta_common as mc

    monkeypatch.setattr(mc, "channel_secret", env.channel_secret)


@pytest.fixture
def wa_account(db, branch):
    from messaging.tests.factories import ChannelAccountFactory

    return ChannelAccountFactory(
        channel="WHATSAPP", env_prefix="WA_MAIN", external_id="PHONE_ID", branch=branch
    )


@pytest.fixture
def fb_account(db, branch):
    from messaging.tests.factories import ChannelAccountFactory

    return ChannelAccountFactory(
        channel="MESSENGER", env_prefix="FB_MAIN", external_id="PAGE_ID", branch=branch
    )


@pytest.fixture
def post_webhook(client, meta_env, django_capture_on_commit_callbacks):
    def _post(account, payload, secret=None):
        body = json.dumps(copy.deepcopy(payload)).encode()
        secret = secret or f"{account.env_prefix.lower()}-secret"
        path = "whatsapp" if account.channel == "WHATSAPP" else "messenger"
        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(
                f"/webhooks/{path}/{account.pk}/",
                data=body,
                content_type="application/json",
                HTTP_X_HUB_SIGNATURE_256=sign(body, secret),
            )
        return response

    return _post
