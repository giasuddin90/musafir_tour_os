"""Expense report and profit & loss (research R23). Read-only queries; nothing is stored."""

from __future__ import annotations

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
from django.utils.translation import gettext_lazy as _

from core.constants import ServiceType
from core.dates import add_months, comparison_range
from core.exceptions import DomainError
from core.money import ZERO, to_money
from finance.models import Expense, ExpenseCategory

SERVICE_LABELS = dict(ServiceType.choices)


def _share(part: Decimal, whole: Decimal) -> Decimal | None:
    """`part` as a percentage of `whole`, one decimal; None when `whole` is zero."""
    if whole == 0:
        return None
    return (part / whole * 100).quantize(Decimal("0.1"))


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
    category: Any = None,
    account: Any = None,
    owner: Any = None,
    page: Any = 1,
    per_page: int = 50,
) -> ExpenseReport:
    """Totals per category with share and change, last-12-month totals and the rows (scoped).

    `per_page` rows a page: the screen shows ten, the print view keeps fifty.
    """
    filters = {"category": category, "account": account, "owner": owner}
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
        .select_related("category", "paid_from", "owner")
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
        Paginator(rows_qs, per_page).get_page(page),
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
class ServiceLine:
    """One service on the P&L page: what it sold, what it cost and what it earned."""

    key: str
    label: str
    sales: Decimal
    costs: Decimal
    previous_gross: Decimal

    @property
    def gross(self) -> Decimal:
        """Sales − vendor costs."""
        return self.sales - self.costs

    @property
    def margin(self) -> Decimal | None:
        """Gross profit as a percentage of sales; None without sales."""
        return _share(self.gross, self.sales)

    @property
    def change(self) -> Decimal:
        """Gross profit minus the comparison period's: a difference, as for the net result."""
        return self.gross - self.previous_gross


@dataclass
class ExpenseLine:
    """One expense category on the P&L page, with its share of all expenses."""

    category: ExpenseCategory
    amount: Decimal
    share: Decimal | None
    previous: Decimal
    change: Decimal | None


@dataclass
class SummaryLine:
    """One step of the short statement: sales, less costs, gross, less expenses, net.

    `less` lines are taken away; `result` lines (gross, net) can go below zero, so their change is
    the difference in taka rather than a percentage."""

    key: str
    label: str
    current: Decimal
    previous: Decimal
    less: bool = False
    result: bool = False

    @property
    def change(self) -> Decimal | None:
        """Percentage change for a sales or cost line; None for results or with no base."""
        return None if self.result else _change(self.current, self.previous)

    @property
    def difference(self) -> Decimal:
        """Current minus previous (signed)."""
        return self.current - self.previous


@dataclass
class ProfitAndLoss:
    """FR-057 result."""

    current: PeriodFigures
    comparison: PeriodFigures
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

    @property
    def sales_change(self) -> Decimal | None:
        """Sales against the comparison period, in percent."""
        return _change(self.current.total_sales, self.comparison.total_sales)

    @property
    def expenses_change(self) -> Decimal | None:
        """Expenses against the comparison period, in percent."""
        return _change(self.current.total_expenses, self.comparison.total_expenses)

    @property
    def service_lines(self) -> list[ServiceLine]:
        """Sales, vendor costs and gross profit side by side, one line per service."""
        c, p = self.current, self.comparison
        return [
            ServiceLine(
                st,
                str(label),
                c.sales.get(st, ZERO),
                c.vendor_costs.get(st, ZERO),
                p.sales.get(st, ZERO) - p.vendor_costs.get(st, ZERO),
            )
            for st, label in self.service_rows
        ]

    @property
    def expense_lines(self) -> list[ExpenseLine]:
        """Each expense category with its share of the period's expenses and its change."""
        c, p = self.current, self.comparison
        lines = []
        for cat in self.category_rows:
            amount = c.expenses.get(cat.pk, ZERO)
            previous = p.expenses.get(cat.pk, ZERO)
            share = _share(amount, c.total_expenses)
            lines.append(ExpenseLine(cat, amount, share, previous, _change(amount, previous)))
        return lines

    @property
    def summary_lines(self) -> list[SummaryLine]:
        """The statement in five steps, for the page's short statement."""
        c, p = self.current, self.comparison
        net = _("Net loss") if self.is_loss else _("Net profit")
        return [
            SummaryLine("sales", str(_("Sales")), c.total_sales, p.total_sales),
            SummaryLine(
                "vendor_costs",
                str(_("Less vendor costs")),
                c.total_vendor_costs,
                p.total_vendor_costs,
                less=True,
            ),
            SummaryLine(
                "gross", str(_("Gross profit")), c.gross_profit, p.gross_profit, result=True
            ),
            SummaryLine(
                "expenses", str(_("Less expenses")), c.total_expenses, p.total_expenses, less=True
            ),
            SummaryLine("net", str(net), c.net_profit, p.net_profit, result=True),
        ]


def _period(start: dt.date, end: dt.date) -> PeriodFigures:
    from sales.services import sales_figures

    figures = sales_figures(start, end)
    qs = Expense.objects.filter(spent_on__gte=start, spent_on__lte=end)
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
    return _period(start, end).net_profit


def monthly_net_profit(end: dt.date) -> list[tuple[dt.date, Decimal]]:
    """Net profit of each of the 12 calendar months up to `end`'s month, oldest first.

    Each month is worked out exactly as the P&L works out a period, so the chart and the
    statement never disagree; that costs one P&L pass per month, a fixed number of queries."""
    first = add_months(end.replace(day=1), -11)
    months = [add_months(first, i) for i in range(12)]
    return [(m, company_net_profit(m, add_months(m, 1) - dt.timedelta(days=1))) for m in months]


def profit_and_loss(start: dt.date, end: dt.date, user: Any) -> ProfitAndLoss:
    """Sales and vendor costs by service type, gross profit, expenses by category, net profit (R23)."""
    if not user.has_perm("finance.view_profit_loss"):
        raise DomainError("FORBIDDEN", "You cannot see the profit & loss.", 403)
    if end < start:
        raise DomainError("RANGE_INVALID", "The end date is before the start date.")
    current = _period(start, end)
    comparison = _period(*comparison_range(start, end))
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
    return ProfitAndLoss(current, comparison, [(t, SERVICE_LABELS[t]) for t in types], categories)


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
    figure: str, key: str, start: dt.date, end: dt.date, user: Any
) -> list[Any]:
    """Records behind one P&L figure; their total equals it."""
    from sales.services import FigureRow, sales_figure_rows

    if not user.has_perm("finance.view_profit_loss"):
        raise DomainError("FORBIDDEN", "You cannot see the profit & loss.", 403)
    if figure in ("sales", "vendor_costs", "cost_missing"):
        return sales_figure_rows(figure, key or None, start, end)
    if figure == "expenses":
        qs = Expense.objects.filter(spent_on__gte=start, spent_on__lte=end).select_related(
            "category"
        )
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
