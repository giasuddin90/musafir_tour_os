"""Permission-driven sidebar menu (US1-1: users see only the modules their role allows).

`features.json` switches groups and items on or off by the keys used here (group key, item URL
name); see `core/features.py`. Add every new item to that file too.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django import template
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext_lazy as _

from core import features

register = template.Library()

FOLD_AFTER = 8


@dataclass(frozen=True)
class SubItem:
    """A page nested under a sidebar item; it lives under the parent's prefix and switch."""

    label: Any
    url_name: str
    prefix: str
    # Shown in place of the label when the sidebar is collapsed to icons.
    icon: str = "dot"


@dataclass(frozen=True)
class MenuItem:
    """One sidebar link, shown when the user holds any of `perms`."""

    label: Any
    url_name: str
    icon: str
    perms: tuple[str, ...]
    prefix: str
    badge: str = ""
    # Shown to every signed-in user linked to an HR employee profile (self service), whatever their perms.
    for_employees: bool = False
    # Other URL prefixes that belong to this page (share links, print views, its own APIs), so
    # they answer 404 with it when it is switched off in features.json.
    also: tuple[str, ...] = ()
    # Pages listed under this item in the sidebar. Their URLs sit under `prefix`, so the
    # item's features.json switch covers them.
    children: tuple[SubItem, ...] = ()

    def is_active(self, path: str) -> bool:
        """`prefix` ending in `$` must match exactly; otherwise it is a path prefix."""
        if self.prefix.endswith("$"):
            return path == self.prefix[:-1]
        return path.startswith(self.prefix)


# (group key used in features.json, label, items)
MENU: list[tuple[str, Any, list[MenuItem]]] = [
    (
        "crm",
        _("CRM"),
        [
            MenuItem(
                _("Inbox"),
                "messaging:inbox",
                "chat-dots",
                ("messaging.view_conversation",),
                "/inbox/",
                "inbox",
                also=("/api/inbox/",),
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
                _("CRM report"),
                "crm:report",
                "graph-up-arrow",
                ("crm.assign_lead",),
                "/crm/report/",
                children=(
                    SubItem(
                        _("Employee report"),
                        "crm:report-employees",
                        "/crm/report/employees/",
                        "person-lines-fill",
                    ),
                    SubItem(
                        _("Lead report"),
                        "crm:report-leads",
                        "/crm/report/leads/",
                        "bar-chart-steps",
                    ),
                ),
            ),
            MenuItem(
                _("Customers"),
                "customers:list",
                "people",
                ("customers.view_customer",),
                "/customers/",
            ),
            MenuItem(
                _("Knowledge base"),
                "knowledge:list",
                "journal-text",
                ("knowledge.view_knowledgearticle",),
                "/knowledge/",
            ),
        ],
    ),
    (
        "sales",
        _("Sales"),
        [
            MenuItem(
                _("Invoices"),
                "sales:invoice-list",
                "receipt",
                ("sales.view_invoice",),
                "/invoices/",
                also=("/s/i/", "/api/invoices/"),
            ),
            MenuItem(
                _("Payments"),
                "sales:payment-list",
                "cash-coin",
                ("sales.view_payment",),
                "/payments/",
                also=("/receipts/", "/s/r/", "/api/payments/"),
            ),
            MenuItem(
                _("Refunds"),
                "sales:refund-list",
                "arrow-counterclockwise",
                ("sales.view_linerefund",),
                "/refunds/",
                also=("/refund-notes/", "/s/n/"),
            ),
        ],
    ),
    (
        "operations",
        _("Operations"),
        [
            MenuItem(
                _("Bookings"),
                "operations:bookings",
                "airplane",
                ("operations.view_servicecase",),
                "/bookings/",
                also=("/s/v/",),
            ),
            MenuItem(
                _("Visa cases"),
                "operations:case-list",
                "passport",
                ("operations.view_servicecase",),
                "/cases/",
            ),
            MenuItem(
                _("Tasks"),
                "operations:tasks",
                "check2-square",
                ("operations.view_task",),
                "/tasks/",
            ),
            MenuItem(
                _("Travel calendar"),
                "operations:calendar",
                "calendar3",
                ("operations.view_servicecase",),
                "/calendar/",
            ),
        ],
    ),
    (
        "vendors",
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
        "accounts",
        _("Accounts"),
        [
            MenuItem(
                _("Expenses"),
                "finance:expense-list",
                "wallet2",
                ("finance.view_expense",),
                "/accounts/expenses/",
                also=("/api/expenses/", "/api/invoice-lines/"),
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
            MenuItem(
                _("Loans"), "investments:loan-list", "bank2", ("investments.view_loan",), "/loans/"
            ),
            MenuItem(
                _("Investors"),
                "investments:investor-list",
                "piggy-bank",
                ("investments.view_investor",),
                "/investors/",
                also=("/investor/",),
            ),
        ],
    ),
    (
        "people",
        _("People & insight"),
        [
            MenuItem(
                _("HR & payroll"),
                "hr:overview",
                "person-workspace",
                ("hr.view_employee",),
                "/hr/$",
            ),
            MenuItem(
                _("Employees"),
                "hr:employee-list",
                "person-vcard",
                ("hr.view_employee",),
                "/hr/employees/",
            ),
            MenuItem(
                _("Attendance"),
                "hr:attendance",
                "calendar-check",
                ("hr.view_attendancerecord",),
                "/hr/attendance/",
            ),
            MenuItem(
                _("Leave"),
                "hr:leave-list",
                "calendar-minus",
                ("hr.view_leaverequest",),
                "/hr/leave/",
            ),
            MenuItem(
                _("Payroll"),
                "hr:payroll-list",
                "cash-stack",
                ("hr.view_payrollrun",),
                "/hr/payroll/",
            ),
            MenuItem(_("My HR"), "hr:me", "person-check", (), "/hr/me/", for_employees=True),
            MenuItem(
                _("Reports"),
                "reports:index",
                "bar-chart-line",
                (
                    "sales.view_invoice",
                    "crm.view_lead",
                    "vendors.view_vendor",
                    "operations.view_servicecase",
                    "finance.view_profit_loss",
                    "sales.view_linerefund",
                    "investments.view_loan",
                ),
                "/reports/",
            ),
        ],
    ),
    (
        "settings",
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
                _("Lead sources"),
                "crm:leadsource-list",
                "signpost-split",
                ("crm.view_leadsource",),
                "/settings/lead-sources/",
            ),
            MenuItem(
                _("Campaign tags"),
                "crm:campaigntag-list",
                "tags",
                ("crm.view_campaigntag",),
                "/settings/campaign-tags/",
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
                _("Document checklists"),
                "operations:checklist-list",
                "card-checklist",
                ("operations.view_checklisttemplate",),
                "/settings/checklists/",
            ),
            MenuItem(
                _("Countries"),
                "core:country-list",
                "globe2",
                ("core.view_country",),
                "/settings/countries/",
            ),
            MenuItem(
                _("Leave types"),
                "hr:leavetype-list",
                "calendar-range",
                ("hr.view_leavetype",),
                "/settings/leave-types/",
            ),
            MenuItem(
                _("HR policy"),
                "hr:policy",
                "clock-history",
                ("hr.change_hrpolicy",),
                "/settings/hr-policy/",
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
    is_employee: bool | None = None
    for _key, label, items in MENU:
        allowed = []
        for item in items:
            if not features.is_on(item.url_name):
                continue
            if item.for_employees:
                if is_employee is None:
                    is_employee = _is_employee(user)
                if not is_employee:
                    continue
            elif not any(user.has_perm(p) for p in item.perms):
                continue
            try:
                reverse(item.url_name)
            except NoReverseMatch:
                continue
            allowed.append(item)
        if allowed:
            groups.append((label, allowed))
    return groups


def _is_employee(user: Any) -> bool:
    """True when the user has an active HR employee profile."""
    try:
        from hr.services import employee_for
    except ImportError:  # pragma: no cover - hr not installed
        return False
    return employee_for(user) is not None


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
    path = request.path if request is not None else None
    # Prefixes nest (/vendors/ holds /vendors/dues/): only the longest match is current, the same
    # rule core.features uses to pick a page's switch.
    matches = [i for _l, its in groups for i in its if path is not None and i.is_active(path)]
    current = max(matches, key=lambda i: len(i.prefix.rstrip("$")), default=None)
    entries = []
    for label, items in groups:
        rows = []
        for item in items:
            here = item is current
            children = [
                {
                    "label": c.label,
                    "icon": c.icon,
                    "url": reverse(c.url_name),
                    "active": path is not None and path.startswith(c.prefix),
                }
                for c in item.children
            ]
            rows.append(
                {
                    "item": item,
                    "url": reverse(item.url_name),
                    # With children the item folds them away (open while on one of them), and the
                    # child page is the current one.
                    "active": here and not children,
                    "open": here and bool(children),
                    "badge": inbox_unread if item.badge == "inbox" else 0,
                    "children": children,
                }
            )
        # Long groups (Settings) fold away unless the user is inside them.
        fold = len(rows) > FOLD_AFTER
        entries.append((label, rows, fold, any(row["active"] or row["open"] for row in rows)))
    poll_url = (
        reverse("messaging:api-inbox")
        if any(i.badge == "inbox" for _l, its in groups for i in its)
        else ""
    )
    return {"groups": entries, "request": request, "inbox_poll_url": poll_url}
