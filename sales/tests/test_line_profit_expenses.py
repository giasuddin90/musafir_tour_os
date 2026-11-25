"""T144: line profit minus linked expenses (US6-4)."""

import datetime as dt
from decimal import Decimal as D

import pytest

from finance.reports import profit_and_loss
from finance.services import record_expense
from sales.models import InvoiceLine
from sales.tests.factories import make_invoice, visa_line

pytestmark = pytest.mark.django_db


def test_visa_line_profit(accountant_user, seller, customer, cats_and_bank, time_machine):
    time_machine.move_to("2026-11-20 10:00 +06:00")
    cats, bank = cats_and_bank
    inv = make_invoice(
        customer,
        seller,
        [visa_line()],
        issue_date=dt.date(2026, 11, 3),
        due_date=dt.date(2026, 11, 3),
    )
    line = inv.lines.get()
    assert line.amounts.profit == D("3000")
    record_expense(
        {
            "spent_on": dt.date(2026, 11, 4),
            "category": cats,
            "amount": "500",
            "paid_from": bank,
            "invoice_line": line.pk,
        },
        None,
        accountant_user,
    )
    line = InvoiceLine.objects.get(pk=line.pk)
    assert line.amounts.profit == D("2500")
    assert InvoiceLine.objects.with_amounts().get(pk=line.pk).profit == D("2500")
    c = profit_and_loss(dt.date(2026, 11, 1), dt.date(2026, 11, 30), accountant_user).current
    assert c.total_vendor_costs == 0 and c.total_expenses == D("500") and c.net_profit == D("2500")


@pytest.fixture
def accountant_user(make_user):
    from core.constants import DataLevel, Module

    return make_user(
        perms=["finance.add_expense", "finance.view_profit_loss", "sales.view_invoice"],
        levels={Module.FINANCE: DataLevel.COMPANY, Module.SALES: DataLevel.COMPANY},
    )


@pytest.fixture
def cats_and_bank(db):
    from finance.models import ExpenseCategory
    from finance.tests.factories import MoneyAccountFactory

    return ExpenseCategory.objects.create(name="Booking-related costs"), MoneyAccountFactory(
        kind="BANK"
    )
