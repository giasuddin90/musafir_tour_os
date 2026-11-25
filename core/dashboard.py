"""Dashboard summary for the signed-in user (only figures their role may see)."""

from __future__ import annotations

from typing import Any

from django.utils import timezone


def dashboard_context(user: Any) -> dict[str, Any]:
    """Cards and shortcut links for the home page."""
    from core.templatetags.menu import visible_menu

    cards: list[dict[str, Any]] = []
    today = timezone.localdate()
    from importlib import import_module

    for perm, module_name in (
        ("crm.view_lead", "crm.services"),
        ("messaging.view_conversation", "messaging.services"),
        ("sales.view_invoice", "sales.services"),
        ("finance.view_profit_loss", "finance.services"),
    ):
        if not user.has_perm(perm):
            continue
        counts = getattr(import_module(module_name), "dashboard_counts", None)
        if counts is not None:
            cards += counts(user, today)
    return {"cards": cards, "menu_groups": visible_menu(user)}
