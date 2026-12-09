"""Expense report and profit & loss (research R23). Read-only queries; nothing is stored."""

from __future__ import annotations

import calendar
import csv
import datetime as dt
import io
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.core.paginator import Paginator
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.urls import reverse
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from core.constants import DataLevel, Module, ServiceType
from core.dates import add_months
from core.exceptions import DomainError
from core.money import ZERO, to_money
from finance.models import Expense, ExpenseCategory

SERVICE_LABELS = dict(ServiceType.choices)


def comparison_range(start: dt.date, end: dt.date) -> tuple[dt.date, dt.date]:
    """Previous calendar month for a whole month; otherwise the same number of days just before."""
    last_day = calendar.monthrange(start.year, start.month)[1]
    if start.day == 1 and end == start.replace(day=last_day):
        prev_end = start - dt.timedelta(days=1)
        return prev_end.replace(day=1), prev_end
    days = (end - start).days + 1
    prev_end = start - dt.timedelta(days=1)
    return prev_end - dt.timedelta(days=days - 1), prev_end


def _share(part: Decimal, whole: Decimal) -> Decimal | None:
    """`part` as a percentage of `whole`, one decimal; None when `whole` is zero."""
    if whole == 0:
        return None
    return (part / whole * 100).quantize(Decimal("0.1"))


@dataclass(frozen=True)
class PeriodPreset:
    """A ready-made reporting period offered above the reports."""

    key: str
    label: str | Promise
    start: dt.date
    end: dt.date


def period_presets(today: dt.date) -> list[PeriodPreset]:
    """This month, last month, this quarter and this year, relative to `today`."""
    month_start = today.replace(day=1)
    month_end = month_start.replace(day=calendar.monthrange(today.year, today.month)[1])
    last_end = month_start - dt.timedelta(days=1)
    quarter_start = month_start.replace(month=(today.month - 1) // 3 * 3 + 1)
    quarter_last = add_months(quarter_start, 2)
    quarter_end = quarter_last.replace(
        day=calendar.monthrange(quarter_last.year, quarter_last.month)[1]
    )
    return [
        PeriodPreset("this_month", _("This month"), month_start, month_end),
        PeriodPreset("last_month", _("Last month"), last_end.replace(day=1), last_end),
        PeriodPreset("this_quarter", _("This quarter"), quarter_start, quarter_end),
        PeriodPreset(
            "this_year",
            _("This year"),
            today.replace(month=1, day=1),
            today.replace(month=12, day=31),
        ),
    ]


def _change(current: Decimal, previous: Decimal) -> Decimal | None:
    if previous == 0:
        return None
    return ((current - previous) / previous * 100).quantize(Decimal("0.1"))


# --------------------------------------------------------------------------- expense report


@dataclass
class CategoryRow:
    """One category line of the expense report."""

    category: ExpenseCategory
    total: Decimal
    share: Decimal
    previous: Decimal
    change: Decimal | None


@dataclass
class ExpenseReport:
    """FR-055b result."""

    start: dt.date
    end: dt.date
    comparison: tuple[dt.date, dt.date]
    total: Decimal
    previous_total: Decimal
    categories: list[CategoryRow]
    months: list[tuple[dt.date, Decimal]]
    page: Any
    filters: dict[str, Any] = field(default_factory=dict)

    @property
    def change(self) -> Decimal | None:
        """Total against the previous period, in percent; None when nothing was spent then."""
        return _change(self.total, self.previous_total)

    @property
    def largest(self) -> CategoryRow | None:
        """The category with the most spending in the period (None with no categories)."""
        return max(self.categories, key=lambda row: row.total, default=None)


def _expenses(user: Any, start: dt.date, end: dt.date, filters: dict[str, Any]) -> Any:
    qs = Expense.objects.visible_to(user).filter(spent_on__gte=start, spent_on__lte=end)
    if filters.get("branch"):
        qs = qs.filter(branch=filters["branch"])
    if filters.get("category"):
        qs = qs.filter(category=filters["category"])
    if filters.get("account"):
        qs = qs.filter(paid_from=filters["account"])
    if filters.get("owner"):
        qs = qs.filter(owner=filters["owner"])
    return qs


def expense_report(
    start: dt.date,
    end: dt.date,
    user: Any,
    *,
    branch: Any = None,
    category: Any = None,
    account: Any = None,
    owner: Any = None,
    page: Any = 1,
) -> ExpenseReport:
    """Totals per category with share and change, last-12-month totals and the rows (scoped)."""
    filters = {"branch": branch, "category": category, "account": account, "owner": owner}
    cstart, cend = comparison_range(start, end)
    current = {
        r["category"]: r["t"]
        for r in _expenses(user, start, end, filters).values("category").annotate(t=Sum("amount"))
    }
    previous = {
        r["category"]: r["t"]
        for r in _expenses(user, cstart, cend, filters).values("category").annotate(t=Sum("amount"))
    }
    total = sum(current.values(), ZERO)
    prev_total = sum(previous.values(), ZERO)
    cats = {c.pk: c for c in ExpenseCategory.objects.filter(pk__in=set(current) | set(previous))}
    rows = []
    for cat_id in sorted(
        set(current) | set(previous), key=lambda i: (cats[i].sort_order, cats[i].name)
    ):
        amount = current.get(cat_id, ZERO)
        prev = previous.get(cat_id, ZERO)
        share = (amount / total * 100).quantize(Decimal("0.1")) if total else Decimal("0")
        rows.append(CategoryRow(cats[cat_id], amount, share, prev, _change(amount, prev)))
    first_month = add_months(end.replace(day=1), -11)
    monthly = {
        (r["m"].date() if isinstance(r["m"], dt.datetime) else r["m"]): r["t"]
        for r in _expenses(user, first_month, end, filters)
        .annotate(m=TruncMonth("spent_on"))
        .values("m")
        .annotate(t=Sum("amount"))
    }
    months = [
        (add_months(first_month, i), monthly.get(add_months(first_month, i), ZERO))
        for i in range(12)
    ]
    rows_qs = (
        _expenses(user, start, end, filters)
        .select_related("category", "paid_from", "owner", "branch")
        .order_by("spent_on", "number")
    )
    return ExpenseReport(
        start,
        end,
        (cstart, cend),
        total,
        prev_total,
        rows,
        months,
        Paginator(rows_qs, 50).get_page(page),
        {k: v for k, v in filters.items() if v},
    )


# --------------------------------------------------------------------------- profit & loss


@dataclass
class PeriodFigures:
    """One column of the P&L."""

    start: dt.date
    end: dt.date
    sales: dict[str, Decimal]
    vendor_costs: dict[str, Decimal]
    expenses: dict[int, Decimal]
    vat_note: Decimal
    cost_missing: int

    @property
    def total_sales(self) -> Decimal:
        """Σ sales."""
        return sum(self.sales.values(), ZERO)

    @property
    def total_vendor_costs(self) -> Decimal:
        """Σ vendor costs."""
        return sum(self.vendor_costs.values(), ZERO)

    @property
    def gross_profit(self) -> Decimal:
        """Sales − vendor costs."""
        return self.total_sales - self.total_vendor_costs

    @property
    def total_expenses(self) -> Decimal:
        """Σ expenses."""
        return sum(self.expenses.values(), ZERO)

    @property
    def net_profit(self) -> Decimal:
        """Gross profit − expenses (signed)."""
        return self.gross_profit - self.total_expenses

    @property
    def gross_margin(self) -> Decimal | None:
        """Gross profit as a percentage of sales; None without sales."""
        return _share(self.gross_profit, self.total_sales)

    @property
    def net_margin(self) -> Decimal | None:
        """Net profit as a percentage of sales; None without sales."""
        return _share(self.net_profit, self.total_sales)


@dataclass
class ProfitAndLoss:
    """FR-057 result."""

    current: PeriodFigures
    comparison: PeriodFigures
    branch: Any
    service_rows: list[tuple[str, str]]
    category_rows: list[ExpenseCategory]

    @property
    def is_loss(self) -> bool:
        """Net loss label."""
        return self.current.net_profit < 0

    @property
    def net_change(self) -> Decimal:
        """Net profit minus the comparison period's (signed): a difference, not a percentage,
        because a percentage of a loss or of zero misleads."""
        return self.current.net_profit - self.comparison.net_profit


def profit_branch(user: Any, branch: Any) -> Any:
    """Users without company-wide FINANCE access only see their own branch."""
    from users.services import data_level

    if data_level(user, Module.FINANCE) == DataLevel.COMPANY:
        return branch
    return user.branch


def _period(start: dt.date, end: dt.date, branch: Any) -> PeriodFigures:
    from sales.services import sales_figures

    figures = sales_figures(start, end, branch)
    qs = Expense.objects.filter(spent_on__gte=start, spent_on__lte=end)
    if branch is not None:
        qs = qs.filter(branch=branch)
    expenses = {
        r["category"]: to_money(r["t"]) for r in qs.values("category").annotate(t=Sum("amount"))
    }
    return PeriodFigures(
        start,
        end,
        figures.sales,
        figures.vendor_costs,
        expenses,
        figures.vat_note,
        figures.cost_missing_count,
    )


def company_net_profit(start: dt.date, end: dt.date) -> Decimal:
    """Company-wide net profit for a period, the same figure the P&L shows (used for investor shares)."""
    return _period(start, end, None).net_profit


def profit_and_loss(
    start: dt.date, end: dt.date, user: Any, *, branch: Any = None
) -> ProfitAndLoss:
    """Sales and vendor costs by service type, gross profit, expenses by category, net profit (R23)."""
    if not user.has_perm("finance.view_profit_loss"):
        raise DomainError("FORBIDDEN", "You cannot see the profit & loss.", 403)
    if end < start:
        raise DomainError("RANGE_INVALID", "The end date is before the start date.")
    branch = profit_branch(user, branch)
    current = _period(start, end, branch)
    comparison = _period(*comparison_range(start, end), branch)
    types = [
        t
        for t in ServiceType.values
        if any(
            t in d
            for d in (
                current.sales,
                current.vendor_costs,
                comparison.sales,
                comparison.vendor_costs,
            )
        )
    ]
    cat_ids = set(current.expenses) | set(comparison.expenses)
    categories = list(ExpenseCategory.objects.filter(pk__in=cat_ids).order_by("sort_order", "name"))
    return ProfitAndLoss(
        current, comparison, branch, [(t, SERVICE_LABELS[t]) for t in types], categories
    )


FIGURE_LABELS = {
    "sales": _("Sales"),
    "vendor_costs": _("Vendor costs"),
    "cost_missing": _("Vendor cost missing"),
    "expenses": _("Expenses"),
}


def figure_title(figure: str, key: str) -> tuple[str, str]:
    """The drill-down page's title: the figure's name and its line (service or category).

    An unknown key gives an empty line name rather than an error: the rows query decides access."""
    label = str(FIGURE_LABELS.get(figure, ""))
    if figure == "expenses":
        category = ExpenseCategory.objects.filter(pk=key).first() if key.isdigit() else None
        return label, category.name if category else ""
    return label, str(SERVICE_LABELS.get(key, ""))


def profit_and_loss_rows(
    figure: str, key: str, start: dt.date, end: dt.date, user: Any, *, branch: Any = None
) -> list[Any]:
    """Records behind one P&L figure; their total equals it."""
    from sales.services import FigureRow, sales_figure_rows

    if not user.has_perm("finance.view_profit_loss"):
        raise DomainError("FORBIDDEN", "You cannot see the profit & loss.", 403)
    branch = profit_branch(user, branch)
    if figure in ("sales", "vendor_costs", "cost_missing"):
        return sales_figure_rows(figure, key or None, start, end, branch)
    if figure == "expenses":
        qs = Expense.objects.filter(spent_on__gte=start, spent_on__lte=end).select_related(
            "category"
        )
        if branch is not None:
            qs = qs.filter(branch=branch)
        if key:
            qs = qs.filter(category_id=key)
        return [
            FigureRow(
                e.spent_on,
                e.category.name,
                f"{e.number} · {e.payee or e.note[:40]}",
                e.amount,
                reverse("finance:expense-detail", args=[e.pk]),
            )
            for e in qs.order_by("spent_on")
        ]
    raise DomainError("FIGURE_UNKNOWN", "Unknown figure.")


# --------------------------------------------------------------------------- CSV


def _csv(rows: list[list[Any]]) -> Iterator[str]:
    yield "﻿"
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    for row in rows:
        writer.writerow(row)
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)


def to_csv(report: Any) -> Iterator[str]:
    """CSV rows (UTF-8 BOM) with the filters first; P&L figures are signed."""
    if isinstance(report, ProfitAndLoss):
        c, p = report.current, report.comparison
        rows: list[list[Any]] = [
            ["Profit & loss"],
            ["Period", f"{c.start:%Y-%m-%d} to {c.end:%Y-%m-%d}"],
            ["Comparison", f"{p.start:%Y-%m-%d} to {p.end:%Y-%m-%d}"],
            ["Branch", str(report.branch) if report.branch else "All branches"],
            [],
            ["Line", "Current", "Comparison"],
        ]
        for st, label in report.service_rows:
            rows.append(
                [f"Sales – {label}", f"{c.sales.get(st, ZERO):.2f}", f"{p.sales.get(st, ZERO):.2f}"]
            )
        rows.append(["Sales", f"{c.total_sales:.2f}", f"{p.total_sales:.2f}"])
        for st, label in report.service_rows:
            rows.append(
                [
                    f"Vendor costs – {label}",
                    f"{c.vendor_costs.get(st, ZERO):.2f}",
                    f"{p.vendor_costs.get(st, ZERO):.2f}",
                ]
            )
        rows.append(["Vendor costs", f"{c.total_vendor_costs:.2f}", f"{p.total_vendor_costs:.2f}"])
        rows.append(["Gross profit", f"{c.gross_profit:.2f}", f"{p.gross_profit:.2f}"])
        for cat in report.category_rows:
            rows.append(
                [
                    f"Expenses – {cat.name}",
                    f"{c.expenses.get(cat.pk, ZERO):.2f}",
                    f"{p.expenses.get(cat.pk, ZERO):.2f}",
                ]
            )
        rows.append(["Expenses", f"{c.total_expenses:.2f}", f"{p.total_expenses:.2f}"])
        rows.append(
            [
                "Net profit" if c.net_profit >= 0 else "Net loss",
                f"{c.net_profit:.2f}",
                f"{p.net_profit:.2f}",
            ]
        )
        rows.append(["VAT collected (note, not income)", f"{c.vat_note:.2f}", f"{p.vat_note:.2f}"])
        return _csv(rows)
    r: ExpenseReport = report
    rows = [["Expense report"], ["Period", f"{r.start:%Y-%m-%d} to {r.end:%Y-%m-%d}"]]
    for key, value in r.filters.items():
        rows.append([key.title(), str(value)])
    rows += [[], ["Category", "Total", "Share %", "Previous", "Change %"]]
    for row in r.categories:
        rows.append(
            [
                row.category.name,
                f"{row.total:.2f}",
                f"{row.share}",
                f"{row.previous:.2f}",
                "" if row.change is None else f"{row.change}",
            ]
        )
    rows += [
        ["Total", f"{r.total:.2f}", "100", f"{r.previous_total:.2f}", ""],
        [],
        ["Number", "Date", "Category", "Payee", "Amount", "Paid from"],
    ]
    for e in r.page.paginator.object_list:
        rows.append(
            [
                e.number,
                f"{e.spent_on:%Y-%m-%d}",
                e.category.name,
                e.payee,
                f"{e.amount:.2f}",
                e.paid_from.name,
            ]
        )
    return _csv(rows)
