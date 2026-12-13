"""Dashboard summary for the signed-in user (only figures their role may see).

Each app's `services.dashboard_counts(user, today)` returns small cards (`key`, `label`, `value`,
`url`, optional `money`). The home page splits them into figure tiles and a "Needs attention" list,
by `key`, so a translated label never changes where a card goes.
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

from django.db.models import Count
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from core import features

# Figure tiles, in the order they appear. The first one is the page's focal figure.
FIGURES: tuple[str, ...] = (
    "receivable",
    "net_profit",
    "open_leads",
    "open_visa_cases",
    "present_today",
)
FOCAL = "receivable"
# Each tile's icon matches its sidebar link, so a figure and its page read as one thing.
FIGURE_ICONS: dict[str, str] = {
    "receivable": "receipt",
    "net_profit": "graph-up",
    "open_leads": "funnel",
    "open_visa_cases": "passport",
    "present_today": "person-check",
}

# "Needs attention" rows, most urgent first: key -> (label, tone, icon). Only counts above zero show.
ATTENTION: dict[str, tuple[Any, str, str]] = {
    "overdue_invoices": (_("Overdue invoices"), "danger", "receipt"),
    "overdue_follow_ups": (_("Overdue follow-ups"), "danger", "alarm"),
    "tickets_on_hold": (_("Air tickets on hold"), "warning", "airplane"),
    "unread_messages": (_("Unread messages"), "info", "chat-dots"),
    "new_leads": (_("New leads to contact"), "info", "person-plus"),
    "leave_requests": (_("Leave requests to approve"), "info", "calendar-minus"),
}
# These link to the follow-ups page, which needs its own permission.
FOLLOW_UP_KEYS = frozenset({"follow_ups_today", "overdue_follow_ups"})

SOURCES: tuple[tuple[str, str], ...] = (
    ("crm.view_lead", "crm.services"),
    ("messaging.view_conversation", "messaging.services"),
    ("sales.view_invoice", "sales.services"),
    ("finance.view_profit_loss", "finance.services"),
    ("hr.view_employee", "hr.services"),
    ("operations.view_servicecase", "operations.services"),
)

# Quick actions under the greeting: (label, url name, icon, permission). The permission is the
# one the target page asks for, so a user never sees a link that answers 404. The sidebar keeps
# every module; these are only the everyday jobs. "New lead" is the page's own header button.
QUICK_ACTIONS: tuple[tuple[Any, str, str, str], ...] = (
    (_("New invoice"), "sales:invoice-new", "receipt", "sales.add_invoice"),
    (_("New customer"), "customers:new", "person-plus", "customers.add_customer"),
    (_("Add expense"), "finance:expense-new", "wallet2", "finance.add_expense"),
    (_("Bookings"), "operations:bookings", "airplane", "operations.view_servicecase"),
    (_("Travel calendar"), "operations:calendar", "calendar3", "operations.view_servicecase"),
    (_("Visa cases"), "operations:case-list", "passport", "operations.view_servicecase"),
)

# Pipeline bar shade per open stage: pale grey early, darker ink as a lead moves on, and the
# brand orange only on the last stage before "Won" (the prototype's funnel).
PIPELINE_SHADES: dict[str, str] = {
    "NEW": "soft",
    "CONTACTED": "soft",
    "REQUIREMENT_COLLECTED": "mid",
    "QUALIFIED": "mid",
    "OFFER_SENT": "ink",
    "FOLLOW_UP": "accent",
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


def _cards(user: Any, today: Any) -> dict[str, dict[str, Any]]:
    """Every card the user's role may see, keyed by `key` (none that link to a page switched off)."""
    cards: dict[str, dict[str, Any]] = {}
    for perm, module_name in SOURCES:
        if not user.has_perm(perm):
            continue
        counts = getattr(import_module(module_name), "dashboard_counts", None)
        if counts is not None:
            cards.update((card["key"], card) for card in counts(user, today))
    if not user.has_perm("crm.view_followup"):
        for key in FOLLOW_UP_KEYS:
            cards.pop(key, None)
    return {key: card for key, card in cards.items() if features.path_enabled(card.get("url", ""))}


def _figures(cards: dict[str, dict[str, Any]], today: Any) -> list[dict[str, Any]]:
    """Figure tiles with a short note under each value."""
    notes: dict[str, Any] = {
        "receivable": gettext("Unpaid on confirmed invoices"),
        "net_profit": date_format(today, "F Y"),
        "open_visa_cases": gettext("Not closed yet"),
        "present_today": gettext("Present or late"),
    }
    if "new_leads" in cards:
        notes["open_leads"] = gettext("%(count)s new") % {"count": cards["new_leads"]["value"]}
    figures = []
    for key in FIGURES:
        if key not in cards:
            continue
        card = dict(cards[key])
        card["focal"] = key == FOCAL
        card["note"] = notes.get(key, "")
        card["loss"] = bool(card.get("money")) and card["value"] < 0
        card["icon"] = FIGURE_ICONS[key]
        # Icons stay neutral; only the focal figure takes the accent, and a loss the danger tone.
        card["tone"] = "danger" if card["loss"] else "accent" if card["focal"] else ""
        if key == "net_profit" and card["loss"]:
            card["label"] = _("Net loss this month")
        figures.append(card)
    return figures


def _attention(cards: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Rows for "Needs attention": only counts above zero, most urgent first."""
    rows = []
    for key, (label, tone, icon) in ATTENTION.items():
        card = cards.get(key)
        if card and card["value"]:
            rows.append({**card, "label": label, "tone": tone, "icon": icon})
    return rows


def _quick_actions(user: Any) -> list[dict[str, Any]]:
    """The quick actions the user's role may open, in the order of `QUICK_ACTIONS`."""
    actions = [
        {"label": label, "url": reverse(url_name), "icon": icon}
        for label, url_name, icon, perm in QUICK_ACTIONS
        if user.has_perm(perm)
    ]
    return [action for action in actions if features.path_enabled(action["url"])]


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
    total = sum(counts.values())
    leads_url = reverse("crm:lead-list")
    rows = [
        {
            "label": LeadStage(stage).label,
            "count": counts.get(stage, 0),
            "max": top,
            "share": round(counts.get(stage, 0) * 100 / total) if total else 0,
            "shade": PIPELINE_SHADES[stage],
            "url": f"{leads_url}?stage={stage}",
        }
        for stage in OPEN_STAGES
    ]
    return {"rows": rows, "total": total}


def _follow_ups(user: Any, today: Any) -> dict[str, Any]:
    """Pending follow-ups due today or earlier: the first few, and how many there are."""
    from crm.constants import FollowUpStatus
    from crm.models import FollowUp

    due = FollowUp.objects.visible_to(user).filter(
        status=FollowUpStatus.PENDING, due_at__date__lte=today
    )
    return {
        "items": list(
            due.select_related("lead", "customer", "assigned_to").order_by("due_at")[
                :TODAY_FOLLOW_UPS
            ]
        ),
        "total": due.count(),
    }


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
    """Figure tiles, the attention list, panels and quick actions for the home page."""
    now = timezone.now()
    today = timezone.localdate()
    cards = _cards(user, today)

    context: dict[str, Any] = {
        "figures": _figures(cards, today),
        "attention": _attention(cards),
        "attention_checked": any(key in cards for key in ATTENTION),
        "quick_actions": _quick_actions(user),
        "greeting": _greeting(now),
        "today": today,
        "now": now,
    }
    if user.has_perm("crm.view_lead") and features.is_on("crm:lead-list"):
        context["pipeline"] = _pipeline(user)
    if user.has_perm("crm.view_followup") and features.is_on("crm:followup-list"):
        context["follow_ups"] = _follow_ups(user, today)
    if user.has_perm("sales.view_invoice") and features.is_on("sales:invoice-list"):
        context["recent_invoices"] = _recent_invoices(user)
    return context
