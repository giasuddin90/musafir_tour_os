"""T131: vendor refund settlement."""

from decimal import Decimal as D

import pytest

from core.exceptions import DomainError
from finance.tests.factories import MoneyAccountFactory
from sales.services import approve_refund, record_payment, request_refund
from sales.tests.factories import make_invoice, ticket_line
from vendors.services import settle_vendor_refund, vendor_balance

pytestmark = pytest.mark.django_db


@pytest.fixture
def pending(seller, approver, customer, abc, cash):
    def _make():
        inv = make_invoice(customer, seller, [ticket_line(abc)])
        record_payment(
            customer,
            {"amount": "80000", "method": "CASH", "receiving_account": cash},
            [{"invoice": inv, "amount": "80000"}],
            seller,
        )
        [refund] = request_refund(
            [inv.lines.get()],
            {"reason": "x", "vendor_refund_amount": "65000", "refund_charge": "10000"},
            seller,
        )
        return approve_refund(refund, approver)

    return _make


def test_received_and_adjusted(make_user, pending, abc):
    manager = make_user(perms=["vendors.settle_vendor_refund"])
    bank = MoneyAccountFactory(kind="BANK", name="City Bank current")
    first = pending()
    assert vendor_balance(abc).owed == D("7000") and vendor_balance(abc).pending_refunds == D(
        "65000"
    )
    settle_vendor_refund(
        first,
        "RECEIVED",
        {"method": "BANK_TRANSFER", "account": bank, "reference": "IN-1"},
        manager,
    )
    first.refresh_from_db()
    assert first.vendor_refund_status == "RECEIVED" and first.vendor_refund_account == bank
    assert vendor_balance(abc).owed == D("72000") and vendor_balance(abc).pending_refunds == 0
    second = pending()
    settle_vendor_refund(second, "ADJUSTED", {}, manager)
    assert vendor_balance(abc).owed == D("79000")
    with pytest.raises(DomainError):
        settle_vendor_refund(second, "ADJUSTED", {}, manager)
