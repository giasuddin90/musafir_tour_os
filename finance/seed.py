"""Finance seed: the expense categories of FR-055a."""

from __future__ import annotations

from typing import Any

from finance.models import ExpenseCategory

CATEGORIES = [
    "Office rent",
    "Salaries & wages",
    "Utilities",
    "Internet & phone",
    "Marketing & ads",
    "Transport & fuel",
    "Office supplies",
    "Bank & wallet charges",
    "Government & licence fees",
    "Staff food & entertainment",
    "Repairs & maintenance",
    "Booking-related costs",
    "Other",
]


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Categories always (roles get finance permissions from core.seed)."""
    for order, name in enumerate(CATEGORIES):
        ExpenseCategory.objects.get_or_create(name=name, defaults={"sort_order": order})
