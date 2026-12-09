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

# Figure tiles, in the order they appear. The first one is the page's focal figure.
FIGURES: tuple[str, ...] = (
    "receivable",
    "net_profit",
    "open_leads",
    "open_visa_cases",
    "present_today",
)
FOCAL = "receivable"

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

# Modules card: a group with more links than fit one row shows the first few, then "+N more".
MODULES_FOLD_AFTER = 7
MODULES_SHOWN = 6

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
    """Every card the user's role may see, keyed by `key`."""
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
    return cards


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


def _modules(user: Any) -> list[dict[str, Any]]:
    """Sidebar groups for the Modules card, with long groups split into shown and folded links."""
    from core.templatetags.menu import visible_menu

    groups = []
    for label, items in visible_menu(user):
        fold = len(items) > MODULES_FOLD_AFTER
        groups.append(
            {
                "label": label,
                "items": items[:MODULES_SHOWN] if fold else items,
                "more": items[MODULES_SHOWN:] if fold else [],
            }
        )
    return groups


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
    leads_url = reverse("crm:lead-list")
    rows = [
        {
            "label": LeadStage(stage).label,
            "count": counts.get(stage, 0),
            "max": top,
            "url": f"{leads_url}?stage={stage}",
        }
        for stage in OPEN_STAGES
    ]
    return {"rows": rows, "total": sum(counts.values())}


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
    """Figure tiles, the attention list, panels and shortcut links for the home page."""
    now = timezone.now()
    today = timezone.localdate()
    cards = _cards(user, today)

    context: dict[str, Any] = {
        "figures": _figures(cards, today),
        "attention": _attention(cards),
        "attention_checked": any(key in cards for key in ATTENTION),
        "modules": _modules(user),
        "greeting": _greeting(now),
        "today": today,
        "now": now,
    }
    if user.has_perm("crm.view_lead"):
        context["pipeline"] = _pipeline(user)
    if user.has_perm("crm.view_followup"):
        context["follow_ups"] = _follow_ups(user, today)
    if user.has_perm("sales.view_invoice"):
        context["recent_invoices"] = _recent_invoices(user)
    return context
