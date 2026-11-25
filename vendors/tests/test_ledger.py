"""T129: vendor ledger rows, signs and the US5 independent test (৳27,000)."""

from decimal import Decimal as D

import pytest

from core.tests.invariants import assert_vendor_invariant
from finance.tests.factories import MoneyAccountFactory
from sales.services import approve_refund, cancel_invoice, reissue_line, request_refund
from sales.tests.factories import make_invoice, ticket_line
from vendors.services import (
    create_vendor,
    record_vendor_payment,
    vendor_balance,
    vendor_ledger_rows,
)

pytestmark = pytest.mark.django_db


def test_us5_independent(seller, approver, customer):
    xyz = create_vendor(
        {"name": "XYZ Air", "vendor_type": "AIRLINE"},
        {"direction": "MUSAFIR_OWES", "amount": "100000", "as_of_date": "2026-10-01"},
        seller,
    )
    make_invoice(customer, seller, [ticket_line(xyz, price="80000", cost="72000")])
    second = make_invoice(customer, seller, [ticket_line(xyz, price="45000", cost="40000")])
    assert vendor_balance(xyz).owed == D("212000")
    bank = MoneyAccountFactory(kind="BANK", name="City Bank current")
    payment = record_vendor_payment(
        xyz,
        {
            "amount": "150000",
            "method": "BANK_TRANSFER",
            "paying_account": bank,
            "reference": "TT-1",
        },
        [],
        seller,
    )
    assert payment.number.startswith("VPY-") and vendor_balance(xyz).owed == D("62000")
    [refund] = request_refund(
        [second.lines.get()],
        {"reason": "x", "vendor_refund_amount": "35000", "refund_charge": "5000"},
        seller,
    )
    approve_refund(refund, approver)
    balance = vendor_balance(xyz)
    assert balance.owed == D("27000") and balance.pending_refunds == D("35000")
    rows = vendor_ledger_rows(xyz)
    assert rows[0].kind == "OPENING" and all(r.url or r.kind == "OPENING" for r in rows)
    assert_vendor_invariant(xyz)


def test_vendor_owes_opening_reissue_and_cancel(seller, customer):
    v = create_vendor(
        {"name": "Al-Safa", "vendor_type": "UMRAH_AGENT"},
        {"direction": "VENDOR_OWES", "amount": "5000", "as_of_date": "2026-10-01"},
        seller,
    )
    inv = make_invoice(customer, seller, [ticket_line(v, price="80000", cost="72000")])
    reissue_line(
        inv.lines.get(),
        {"vendor_cost": "5000", "customer_charge": "6500", "reason": "date"},
        seller,
    )
    assert vendor_balance(v).owed == D("72000")  # -5000 + 72000 + 5000
    other = make_invoice(customer, seller, [ticket_line(v, price="10000", cost="9000")])
    cancel_invoice(other, "x", {other.lines.get().pk: "1000"}, seller)
    assert vendor_balance(v).owed == D("73000")
    assert_vendor_invariant(v)
