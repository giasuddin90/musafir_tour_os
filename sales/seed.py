"""Sales seed: the demo service list (price list)."""

from __future__ import annotations

from typing import Any

from core.demo import data
from sales.models import ServiceItem
from vendors.models import Vendor


def ensure_service_list(vendors: dict[str, Any]) -> dict[str, ServiceItem]:
    """Create the missing demo price list items; return every item by service type.

    `vendors` maps the keys of `core.demo.data.VENDORS` to vendors. Items that already exist
    (matched by name) are left exactly as they are: seeds only add rows.
    """
    items: dict[str, ServiceItem] = {}
    for order, (name, service_type, price, vendor_key) in enumerate(data.SERVICE_LIST):
        items[service_type], _created = ServiceItem.objects.get_or_create(
            name=name,
            defaults={
                "service_type": service_type,
                "default_price": price,
                "default_vendor": vendors.get(vendor_key),
                "sort_order": order,
            },
        )
    return items


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Demo service list (roles already get sales permissions from core.seed)."""
    if not context["demo"]:
        return
    vendors = {
        key: Vendor.objects.filter(name=name).order_by("created_at").first()
        for key, (name, _kind, _days) in data.VENDORS.items()
    }
    ensure_service_list(vendors)
    stdout.write("Demo service list ready.")
