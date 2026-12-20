"""Figures the redesigned P&L page shows: margins, the change against the comparison, presets."""

import datetime as dt
from decimal import Decimal as D

import pytest

from core.dates import period_presets
from finance.reports import ExpenseReport, PeriodFigures, ProfitAndLoss

JAN = dt.date(2026, 1, 1)


def figures(sales: str, costs: str, expenses: str) -> PeriodFigures:
    """One P&L column with a single service and a single expense category."""
    return PeriodFigures(
        JAN,
        JAN,
        {"AIR_TICKET": D(sales)},
        {"AIR_TICKET": D(costs)},
        {1: D(expenses)},
        D("0"),
        0,
    )


def test_margins_are_shares_of_sales() -> None:
    f = figures("1000", "800", "50")
    assert f.gross_margin == D("20.0")
    assert f.net_margin == D("15.0")


def test_margins_are_none_without_sales() -> None:
    f = figures("0", "0", "50")
    assert f.gross_margin is None
    assert f.net_margin is None


def test_net_change_is_the_difference_from_the_comparison() -> None:
    pl = ProfitAndLoss(figures("1000", "800", "50"), figures("900", "800", "200"), [], [])
    assert pl.net_change == D("250")
    worse = ProfitAndLoss(figures("900", "800", "200"), figures("1000", "800", "50"), [], [])
    assert worse.net_change == D("-250")


def test_service_expense_and_summary_lines() -> None:
    from finance.models import ExpenseCategory

    rent = ExpenseCategory(pk=1, name="Rent")
    pl = ProfitAndLoss(
        figures("1000", "800", "50"),
        figures("500", "450", "0"),
        [("AIR_TICKET", "Air ticket")],
        [rent],
    )
    (air,) = pl.service_lines
    assert (air.label, air.sales, air.costs, air.gross) == (
        "Air ticket",
        D("1000"),
        D("800"),
        D("200"),
    )
    assert air.margin == D("20.0") and air.previous_gross == D("50") and air.change == D("150")
    (line,) = pl.expense_lines
    assert line.category is rent and line.amount == D("50") and line.share == D("100.0")
    assert line.previous == D("0") and line.change is None
    keys = [s.key for s in pl.summary_lines]
    assert keys == ["sales", "vendor_costs", "gross", "expenses", "net"]
    sales, costs, gross, expenses, net = pl.summary_lines
    assert sales.change == D("100.0") and not sales.result and sales.less is False
    assert costs.less and expenses.less and costs.change == D("77.8")
    assert (costs.label, expenses.label) == ("Less vendor costs", "Less expenses")
    assert gross.result and gross.change is None and gross.difference == D("150")
    assert net.current == D("150") and net.difference == D("100")
    assert pl.sales_change == D("100.0") and pl.expenses_change is None


def test_expense_share_is_none_without_expenses() -> None:
    from finance.models import ExpenseCategory

    pl = ProfitAndLoss(
        figures("1000", "800", "0"), figures("0", "0", "40"), [], [ExpenseCategory(pk=1)]
    )
    assert pl.expense_lines[0].share is None and pl.expense_lines[0].change == D("-100.0")
    loss = ProfitAndLoss(figures("100", "80", "50"), figures("0", "0", "0"), [], [])
    assert loss.summary_lines[-1].label == "Net loss"


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (
            dt.date(2026, 12, 9),
            {
                "this_month": (dt.date(2026, 12, 1), dt.date(2026, 12, 31)),
                "last_month": (dt.date(2026, 11, 1), dt.date(2026, 11, 30)),
                "this_quarter": (dt.date(2026, 10, 1), dt.date(2026, 12, 31)),
                "this_year": (dt.date(2026, 1, 1), dt.date(2026, 12, 31)),
            },
        ),
        (
            dt.date(2026, 1, 15),
            {
                "this_month": (dt.date(2026, 1, 1), dt.date(2026, 1, 31)),
                "last_month": (dt.date(2025, 12, 1), dt.date(2025, 12, 31)),
                "this_quarter": (dt.date(2026, 1, 1), dt.date(2026, 3, 31)),
                "this_year": (dt.date(2026, 1, 1), dt.date(2026, 12, 31)),
            },
        ),
    ],
)
def test_period_presets(today: dt.date, expected: dict) -> None:
    presets = period_presets(today)
    assert {p.key: (p.start, p.end) for p in presets} == expected
    assert all(str(p.label) for p in presets)


@pytest.mark.django_db
def test_pl_page_marks_the_preset_and_links_lines_with_the_period(
    client, accountant, cats, bank, time_machine
) -> None:
    from finance.services import record_expense

    time_machine.move_to("2026-11-20 10:00 +06:00")
    record_expense(
        {
            "spent_on": dt.date(2026, 11, 5),
            "category": cats["Office rent"],
            "amount": "6000",
            "paid_from": bank,
        },
        None,
        accountant,
    )
    client.force_login(accountant)
    response = client.get("/accounts/profit-loss/")
    html = response.content.decode()
    assert response.status_code == 200
    assert [p.key for p in response.context["presets"]][0] == "this_month"
    assert 'aria-current="page">This month' in html
    assert f"figure=expenses&amp;key={cats['Office rent'].pk}&amp;start=2026-11-01" in html
    assert "Net profit" in html or "Net loss" in html
    # Charts: sales by service (none yet) and net profit per month, the rent a loss in November.
    assert response.context["sales_chart"]["labels"] == []
    months = response.context["net_chart"]
    assert months["labels"][-1] == "Nov 2026" and months["values"][-1] == "-6000.00"
    assert months["marked"] == [False] * 11 + [True]  # this month is the period
    assert 'id="pl-months-data"' in html
    # One filter card, the short statement, and the per-service and per-category tables.
    assert 'class="card mf-card ven-filterbar"' in html and 'class="table mf-table fin-sum' in html
    assert "No sales in this period" in html and 'id="pl-exp-h"' in html
    printed = client.get("/accounts/profit-loss/print/")
    assert b'data-module="chart"' not in printed.content


@pytest.mark.django_db
def test_figure_title_names_the_figure_and_its_line(cats) -> None:
    from finance.reports import figure_title

    assert figure_title("sales", "AIR_TICKET") == ("Sales", "Air ticket")
    assert figure_title("vendor_costs", "") == ("Vendor costs", "")
    assert figure_title("cost_missing", "") == ("Vendor cost missing", "")
    rent = cats["Office rent"]
    assert figure_title("expenses", str(rent.pk)) == ("Expenses", "Office rent")
    assert figure_title("expenses", "nope") == ("Expenses", "")
    assert figure_title("sales", "NOPE") == ("Sales", "")


@pytest.mark.django_db
def test_drill_down_page_has_a_readable_title_and_keeps_the_period(
    client, accountant, cats, bank, time_machine
) -> None:
    from finance.services import record_expense

    time_machine.move_to("2026-11-20 10:00 +06:00")
    expense = record_expense(
        {
            "spent_on": dt.date(2026, 11, 5),
            "category": cats["Office rent"],
            "amount": "6000",
            "paid_from": bank,
        },
        None,
        accountant,
    )
    client.force_login(accountant)
    rent = cats["Office rent"].pk
    html = client.get(
        f"/accounts/profit-loss/rows/?figure=expenses&key={rent}&start=2026-11-01&end=2026-11-30"
    ).content.decode()
    assert "Expenses: Office rent" in html
    assert f'href="/accounts/expenses/{expense.pk}/"' in html
    assert "start=2026-11-01&amp;end=2026-11-30" in html
    empty = client.get(
        "/accounts/profit-loss/rows/?figure=expenses&key=999999&start=2026-11-01&end=2026-11-30"
    ).content.decode()
    assert "No records make up this figure" in empty


def _report(total: str, previous: str, rows: list) -> "ExpenseReport":
    from finance.reports import ExpenseReport

    return ExpenseReport(JAN, JAN, (JAN, JAN), D(total), D(previous), rows, [], None)


def test_expense_report_change_and_largest_category() -> None:
    from types import SimpleNamespace

    from finance.reports import CategoryRow

    rent = CategoryRow(SimpleNamespace(name="Rent"), D("300"), D("75.0"), D("200"), D("50.0"))
    ads = CategoryRow(SimpleNamespace(name="Ads"), D("100"), D("25.0"), D("50"), D("100.0"))
    report = _report("400", "250", [ads, rent])
    assert report.change == D("60.0")
    assert report.largest is rent
    empty = _report("0", "0", [])
    assert empty.change is None
    assert empty.largest is None
