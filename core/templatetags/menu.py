"""Permission-driven sidebar menu (US1-1: users see only the modules their role allows)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django import template
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext_lazy as _

register = template.Library()


@dataclass(frozen=True)
class MenuItem:
    """One sidebar link, shown when the user holds any of `perms`."""

    label: Any
    url_name: str
    icon: str
    perms: tuple[str, ...]
    prefix: str
    badge: str = ""


MENU: list[tuple[Any, list[MenuItem]]] = [
    (
        _("Sales"),
        [
            MenuItem(
                _("Inbox"),
                "messaging:inbox",
                "chat-dots",
                ("messaging.view_conversation",),
                "/inbox/",
                "inbox",
            ),
            MenuItem(_("Leads"), "crm:lead-list", "funnel", ("crm.view_lead",), "/leads/"),
            MenuItem(
                _("Follow-ups"),
                "crm:followup-list",
                "alarm",
                ("crm.view_followup",),
                "/follow-ups/",
            ),
            MenuItem(
                _("Customers"),
                "customers:list",
                "people",
                ("customers.view_customer",),
                "/customers/",
            ),
            MenuItem(
                _("Invoices"),
                "sales:invoice-list",
                "receipt",
                ("sales.view_invoice",),
                "/invoices/",
            ),
            MenuItem(
                _("Payments"),
                "sales:payment-list",
                "cash-coin",
                ("sales.view_payment",),
                "/payments/",
            ),
            MenuItem(
                _("Refunds"),
                "sales:refund-list",
                "arrow-counterclockwise",
                ("sales.view_linerefund",),
                "/refunds/",
            ),
        ],
    ),
    (
        _("Vendors"),
        [
            MenuItem(
                _("Vendors"), "vendors:list", "building", ("vendors.view_vendor",), "/vendors/"
            ),
            MenuItem(
                _("Vendor dues"),
                "vendors:dues",
                "hourglass-split",
                ("sales.view_cost_price",),
                "/vendors/dues/",
            ),
        ],
    ),
    (
        _("Accounts"),
        [
            MenuItem(
                _("Expenses"),
                "finance:expense-list",
                "wallet2",
                ("finance.view_expense",),
                "/accounts/expenses/",
            ),
            MenuItem(
                _("Expense report"),
                "finance:expense-report",
                "pie-chart",
                ("finance.view_expense",),
                "/accounts/expense-report/",
            ),
            MenuItem(
                _("Profit & loss"),
                "finance:profit-loss",
                "graph-up",
                ("finance.view_profit_loss",),
                "/accounts/profit-loss/",
            ),
        ],
    ),
    (
        _("Settings"),
        [
            MenuItem(
                _("Company"),
                "company:profile",
                "briefcase",
                ("company.change_companyprofile",),
                "/settings/company/",
            ),
            MenuItem(
                _("Preferences"),
                "company:preferences",
                "sliders",
                ("company.change_companysettings",),
                "/settings/preferences/",
            ),
            MenuItem(
                _("Branches"),
                "company:branch-list",
                "geo-alt",
                ("company.view_branch",),
                "/settings/branches/",
            ),
            MenuItem(
                _("Staff"),
                "users:user-list",
                "person-badge",
                ("users.view_user",),
                "/settings/users/",
            ),
            MenuItem(
                _("Roles"),
                "users:role-list",
                "shield-lock",
                ("users.change_role",),
                "/settings/roles/",
            ),
            MenuItem(
                _("Templates"),
                "company:template-list",
                "chat-square-text",
                ("company.view_messagetemplate",),
                "/settings/templates/",
            ),
            MenuItem(
                _("Channels"),
                "messaging:channel-list",
                "whatsapp",
                ("messaging.view_channelaccount",),
                "/settings/channels/",
            ),
            MenuItem(
                _("Assignment rules"),
                "crm:rule-list",
                "shuffle",
                ("crm.view_assignmentrule",),
                "/settings/assignment-rules/",
            ),
            MenuItem(
                _("Loss reasons"),
                "crm:lossreason-list",
                "x-octagon",
                ("crm.view_lossreason",),
                "/settings/loss-reasons/",
            ),
            MenuItem(
                _("Service list"),
                "sales:service-list",
                "list-check",
                ("sales.view_serviceitem",),
                "/settings/services/",
            ),
            MenuItem(
                _("Money accounts"),
                "finance:account-list",
                "bank",
                ("finance.view_moneyaccount",),
                "/settings/money-accounts/",
            ),
            MenuItem(
                _("Expense categories"),
                "finance:category-list",
                "tags",
                ("finance.view_expensecategory",),
                "/settings/expense-categories/",
            ),
            MenuItem(
                _("Audit trail"),
                "audit:list",
                "journal-text",
                ("audit.view_auditentry",),
                "/settings/audit/",
            ),
        ],
    ),
]


def visible_menu(user: Any) -> list[tuple[Any, list[MenuItem]]]:
    """Menu groups and items the user may open (links that do not resolve are skipped)."""
    groups = []
    for label, items in MENU:
        allowed = []
        for item in items:
            if not any(user.has_perm(p) for p in item.perms):
                continue
            try:
                reverse(item.url_name)
            except NoReverseMatch:
                continue
            allowed.append(item)
        if allowed:
            groups.append((label, allowed))
    return groups


@register.inclusion_tag("includes/menu.html", takes_context=True)
def sidebar_menu(context: Any) -> dict[str, Any]:
    """Render the sidebar for the signed-in user."""
    request = context.get("request")
    user = getattr(request, "user", None)
    groups = visible_menu(user) if user is not None and user.is_authenticated else []
    inbox_unread = 0
    if any(item.badge == "inbox" for _label, items in groups for item in items):
        try:
            from messaging.services import unread_total

            inbox_unread = unread_total(user)
        except ImportError:  # pragma: no cover - messaging not installed
            inbox_unread = 0
    entries = []
    for label, items in groups:
        rows = []
        for item in items:
            rows.append(
                {
                    "item": item,
                    "url": reverse(item.url_name),
                    "active": request is not None and request.path.startswith(item.prefix),
                    "badge": inbox_unread if item.badge == "inbox" else 0,
                }
            )
        entries.append((label, rows))
    poll_url = (
        reverse("messaging:api-inbox")
        if any(i.badge == "inbox" for _l, its in groups for i in its)
        else ""
    )
    return {"groups": entries, "request": request, "inbox_poll_url": poll_url}
