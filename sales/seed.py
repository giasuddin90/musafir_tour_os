"""Sales seed: demo service list."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sales.models import ServiceItem
from vendors.models import Vendor

SERVICES = [
    ("Air ticket", "AIR_TICKET", None, "ABC Consolidator"),
    ("Visa processing fee", "VISA", Decimal("3000"), None),
    ("Hotel booking", "HOTEL", None, None),
    ("Umrah package", "HAJJ_UMRAH", Decimal("185000"), "Al-Safa Travels"),
    ("Tour package", "TOUR", None, None),
]


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Demo service list (roles already get sales permissions from core.seed)."""
    if not context["demo"]:
        return
    for order, (name, service_type, price, vendor_name) in enumerate(SERVICES):
        vendor = Vendor.objects.filter(name=vendor_name).first() if vendor_name else None
        ServiceItem.objects.get_or_create(
            name=name,
            defaults={
                "service_type": service_type,
                "default_price": price,
                "default_vendor": vendor,
                "sort_order": order,
            },
        )
    stdout.write("Demo service list ready.")
