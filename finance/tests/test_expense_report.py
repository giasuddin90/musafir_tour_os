"""T141: expense report."""

import datetime as dt
from decimal import Decimal as D

import pytest

from core.constants import DataLevel, Module
from core.dates import comparison_range
from finance.reports import expense_report
from finance.services import record_expense

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "start,end,expected",
    [
        (
            dt.date(2026, 11, 1),
            dt.date(2026, 11, 30),
            (dt.date(2026, 10, 1), dt.date(2026, 10, 31)),
        ),
        (dt.date(2028, 3, 1), dt.date(2028, 3, 31), (dt.date(2028, 2, 1), dt.date(2028, 2, 29))),
        (dt.date(2026, 3, 1), dt.date(2026, 3, 31), (dt.date(2026, 2, 1), dt.date(2026, 2, 28))),
        (
            dt.date(2026, 11, 10),
            dt.date(2026, 11, 19),
            (dt.date(2026, 10, 31), dt.date(2026, 11, 9)),
        ),
    ],
)
def test_comparison_range(start, end, expected):
    assert comparison_range(start, end) == expected


def test_story_6_numbers(accountant, cats, bank, cash, time_machine):
    time_machine.move_to("2026-11-28 10:00 +06:00")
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
    record_expense(
        {
            "spent_on": dt.date(2026, 11, 6),
            "category": cats["Internet & phone"],
            "amount": "1500",
            "paid_from": cash,
        },
        None,
        accountant,
    )
    record_expense(
        {
            "spent_on": dt.date(2026, 10, 6),
            "category": cats["Internet & phone"],
            "amount": "1000",
            "paid_from": cash,
        },
        None,
        accountant,
    )
    report = expense_report(dt.date(2026, 11, 1), dt.date(2026, 11, 30), accountant)
    assert report.total == D("7500")
    rows = {r.category.name: (r.total, r.share, r.change) for r in report.categories}
    assert rows["Office rent"] == (D("6000"), D("80.0"), None)
    assert rows["Internet & phone"][:2] == (D("1500"), D("20.0")) and rows["Internet & phone"][
        2
    ] == D("50.0")
    months = dict(report.months)
    assert (
        months[dt.date(2026, 11, 1)] == D("7500")
        and months[dt.date(2026, 10, 1)] == D("1000")
        and len(report.months) == 12
    )
    filtered = expense_report(
        dt.date(2026, 11, 1), dt.date(2026, 11, 30), accountant, category=cats["Office rent"]
    )
    assert filtered.total == D("6000")


def test_scope_own(make_user, cats, bank):
    a = make_user(
        perms=["finance.add_expense", "finance.view_expense"],
        levels={Module.FINANCE: DataLevel.OWN},
    )
    b = make_user(
        perms=["finance.add_expense", "finance.view_expense"],
        levels={Module.FINANCE: DataLevel.OWN},
    )
    record_expense({"category": cats["Utilities"], "amount": "100", "paid_from": bank}, None, a)
    record_expense({"category": cats["Utilities"], "amount": "200", "paid_from": bank}, None, b)
    from django.utils import timezone

    today = timezone.localdate()
    assert expense_report(today.replace(day=1), today, a).total == D("100")
