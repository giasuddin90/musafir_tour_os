"""Vendor demo data."""

from __future__ import annotations

from typing import Any

from core.demo import data
from vendors.models import Vendor

# A SAMPLE phone number for the first demo vendor (not a real number's owner).
EXTRA = {"ABC Consolidator": {"phone": "+8801711222333"}}


def seed(context: dict[str, Any], stdout: Any) -> None:
    """The demo vendors, one per service type (existing vendors are left as they are)."""
    if not context["demo"]:
        return
    for name, kind, days in data.VENDORS.values():
        Vendor.objects.get_or_create(
            name=name,
            defaults={"vendor_type": kind, "default_payment_days": days, **EXTRA.get(name, {})},
        )
    stdout.write("Demo vendors ready.")
