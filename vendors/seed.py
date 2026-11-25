"""Vendor demo data."""

from __future__ import annotations

from typing import Any

from vendors.models import Vendor


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Demo vendors ABC Consolidator and Al-Safa Travels."""
    if not context["demo"]:
        return
    Vendor.objects.get_or_create(
        name="ABC Consolidator",
        vendor_type="CONSOLIDATOR",
        defaults={"default_payment_days": 7, "phone": "+8801711222333"},
    )
    Vendor.objects.get_or_create(
        name="Al-Safa Travels", vendor_type="UMRAH_AGENT", defaults={"default_payment_days": 14}
    )
    stdout.write("Demo vendors ready.")
