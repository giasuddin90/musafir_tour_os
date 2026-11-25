"""Messaging demo data: one WhatsApp and one Messenger account."""

from __future__ import annotations

from typing import Any

from messaging.models import ChannelAccount


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Demo channel accounts (secrets come from WA_MAIN_* / FB_MAIN_* env vars)."""
    if not context["demo"]:
        return
    ChannelAccount.objects.get_or_create(
        channel="WHATSAPP",
        env_prefix="WA_MAIN",
        defaults={"display_name": "Musafir WhatsApp", "external_id": "100000000000001"},
    )
    ChannelAccount.objects.get_or_create(
        channel="MESSENGER",
        env_prefix="FB_MAIN",
        defaults={"display_name": "Musafir Facebook page", "external_id": "200000000000001"},
    )
    stdout.write("Demo channel accounts ready (set WA_MAIN_* and FB_MAIN_* in .env).")
