"""Dashboard summary for the signed-in user (only figures their role may see)."""

from __future__ import annotations

from importlib import import_module
from typing import Any

from django.db.models import Count
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

# Icon tile and chip tone for each home-page card (prototype KPI tiles), keyed by card label.
CARD_STYLE: dict[str, tuple[str, str]] = {
    "Open leads": ("people", "accent"),
    "New leads": ("person-plus", "info"),
    "Follow-ups today": ("alarm", "accent"),
    "Overdue follow-ups": ("exclamation-circle", "danger"),
    "Unread messages": ("chat-dots", "info"),
    "Overdue invoices": ("clock-history", "danger"),
    "Receivable": ("wallet2", "warning"),
    "Net profit this month": ("graph-up-arrow", "success"),
    "Present today": ("person-check", "success"),
    "Leave requests": ("calendar-minus", "info"),
    "Tickets on hold": ("airplane", "warning"),
    "Open visa cases": ("passport", "info"),
}

RECENT_INVOICES = 6
TODAY_FOLLOW_UPS = 5


def _greeting(now: Any) -> Any:
    hour = timezone.localtime(now).hour
    if hour < 12:
        return _("Good morning")
    if hour < 17:
        return _("Good afternoon")
    return _("Good evening")


def _pipeline(user: Any) -> dict[str, Any]:
    """Open leads per stage, as bar rows (prototype 'Lead pipeline')."""
    from crm.constants import OPEN_STAGES, LeadStage
    from crm.models import Lead

    counts = dict(
        Lead.objects.visible_to(user)
        .open()
        .values_list("stage")
        .annotate(n=Count("pk"))
        .values_list("stage", "n")
    )
    top = max(counts.values(), default=0) or 1
    rows = [
        {
            "label": LeadStage(stage).label,
            "count": counts.get(stage, 0),
            "max": top,
            "url": f"/leads/?stage={stage}",
        }
        for stage in OPEN_STAGES
    ]
    return {"rows": rows, "total": sum(counts.values())}


def _follow_ups(user: Any, today: Any) -> list[Any]:
    from crm.constants import FollowUpStatus
    from crm.models import FollowUp

    return list(
        FollowUp.objects.visible_to(user)
        .filter(status=FollowUpStatus.PENDING, due_at__date__lte=today)
        .select_related("lead", "customer")
        .order_by("due_at")[:TODAY_FOLLOW_UPS]
    )


def _recent_invoices(user: Any) -> list[Any]:
    from sales.models import Invoice

    return list(
        Invoice.objects.visible_to(user)
        .confirmed()
        .with_totals()
        .select_related("customer")
        .order_by("-issue_date", "-created_at")[:RECENT_INVOICES]
    )


def dashboard_context(user: Any) -> dict[str, Any]:
    """Cards, panels and shortcut links for the home page."""
    from core.templatetags.menu import visible_menu

    cards: list[dict[str, Any]] = []
    now = timezone.now()
    today = timezone.localdate()

    for perm, module_name in (
        ("crm.view_lead", "crm.services"),
        ("messaging.view_conversation", "messaging.services"),
        ("sales.view_invoice", "sales.services"),
        ("finance.view_profit_loss", "finance.services"),
        ("hr.view_employee", "hr.services"),
        ("operations.view_servicecase", "operations.services"),
    ):
        if not user.has_perm(perm):
            continue
        counts = getattr(import_module(module_name), "dashboard_counts", None)
        if counts is not None:
            cards += counts(user, today)
    for card in cards:
        card["icon"], card["tone"] = CARD_STYLE.get(str(card["label"]), ("circle", "neutral"))

    context: dict[str, Any] = {
        "cards": cards,
        "menu_groups": visible_menu(user),
        "greeting": _greeting(now),
        "today": today,
    }
    if user.has_perm("crm.view_lead"):
        context["pipeline"] = _pipeline(user)
    if user.has_perm("crm.view_followup"):
        context["follow_ups"] = _follow_ups(user, today)
    if user.has_perm("sales.view_invoice"):
        context["recent_invoices"] = _recent_invoices(user)
    return context
