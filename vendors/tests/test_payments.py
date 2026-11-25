"""T130: vendor payments."""

from decimal import Decimal as D

import pytest

from core.exceptions import DomainError
from finance.tests.factories import MoneyAccountFactory
from sales.services import possible_duplicate_payments
from sales.tests.factories import make_invoice, ticket_line
from vendors.services import dues, record_vendor_payment, vendor_balance

pytestmark = pytest.mark.django_db


def test_allocation_limits_and_duplicates(seller, customer, abc):
    bank = MoneyAccountFactory(kind="BANK")
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    line = inv.lines.get()
    with pytest.raises(DomainError):
        record_vendor_payment(
            abc,
            {
                "amount": "80000",
                "method": "BANK_TRANSFER",
                "paying_account": bank,
                "reference": "R1",
            },
            [{"line": line, "amount": "73000"}],
            seller,
        )
    record_vendor_payment(
        abc,
        {"amount": "70000", "method": "BANK_TRANSFER", "paying_account": bank, "reference": "R1"},
        [{"line": line, "amount": "70000"}],
        seller,
    )
    assert vendor_balance(abc).owed == D("2000")
    assert [r.remaining for r in dues(abc)] == [D("2000")]
    assert possible_duplicate_payments("BANK_TRANSFER", "r1")[0]["kind"] == "vendor"
    with pytest.raises(DomainError) as err:
        record_vendor_payment(
            abc, {"amount": "1", "method": "BANK_TRANSFER", "paying_account": bank}, [], seller
        )
    assert err.value.code == "REFERENCE_REQUIRED"


def test_unallocated_applied_oldest_first_for_display(seller, customer, abc):
    import datetime as dt

    cash = MoneyAccountFactory(kind="CASH")
    make_invoice(
        customer,
        seller,
        [ticket_line(abc, price="20000", cost="10000", travel_date=dt.date(2026, 12, 1))],
    )
    make_invoice(
        customer,
        seller,
        [ticket_line(abc, price="20000", cost="10000", travel_date=dt.date(2026, 12, 20))],
    )
    record_vendor_payment(
        abc, {"amount": "12000", "method": "CASH", "paying_account": cash}, [], seller
    )
    rows = dues(abc)
    assert [(r.due_date.day, r.remaining) for r in rows] == [(20, D("8000"))]
