"""T105: customer ledger rows and signs (research R18) + invariants."""

from decimal import Decimal as D

import pytest

from core.tests.invariants import assert_customer_invariant
from customers.services import create_opening_balance
from sales.services import (
    approve_refund,
    cancel_invoice,
    customer_balance,
    customer_credit,
    customer_ledger_rows,
    pay_out_customer_refund,
    record_payment,
    reissue_line,
    request_refund,
)
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db


def test_rows_and_signs(seller, approver, customer, abc, cash):
    create_opening_balance(customer, "CUSTOMER_OWES", "1000", "2026-01-01", "", seller)
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    record_payment(
        customer,
        {"amount": "80000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "80000"}],
        seller,
    )
    line = inv.lines.get()
    reissue_line(line, {"vendor_cost": "0", "customer_charge": "500", "reason": "x"}, seller)
    [refund] = request_refund(
        [line], {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "10500"}, seller
    )
    approve_refund(refund, approver)
    kinds = [(r.kind, r.amount) for r in customer_ledger_rows(customer)]
    assert kinds[0] == ("OPENING", D("1000"))
    assert ("INVOICE", D("80000")) in kinds and ("REISSUE", D("500")) in kinds
    assert ("PAYMENT", D("-80000")) in kinds and ("REFUND", D("-70000")) in kinds
    credit = customer_credit(customer)
    assert credit == D("69500")
    pay_out_customer_refund(
        customer, credit, {"method": "CASH", "paying_account": cash}, seller, refund
    )
    assert ("PAYOUT", credit) in [(r.kind, r.amount) for r in customer_ledger_rows(customer)]
    assert customer_balance(customer) == D("1000")  # only the opening balance is still owed
    assert_customer_invariant(customer)


def test_credit_payment_adds_no_row_and_cancel_reverses(seller, customer, abc, cash):
    a = make_invoice(customer, seller, [visa_line("1000")])
    record_payment(
        customer,
        {"amount": "1500", "method": "CASH", "receiving_account": cash},
        [{"invoice": a, "amount": "1000"}],
        seller,
    )
    b = make_invoice(customer, seller, [visa_line("500")])
    before = len(customer_ledger_rows(customer))
    record_payment(
        customer,
        {"amount": "500", "method": "CUSTOMER_CREDIT"},
        [{"invoice": b, "amount": "500"}],
        seller,
    )
    assert len(customer_ledger_rows(customer)) == before
    c = make_invoice(customer, seller, [ticket_line(abc)])
    cancel_invoice(c, "plan changed", {}, seller)
    assert ("CANCEL", D("-80000")) in [(r.kind, r.amount) for r in customer_ledger_rows(customer)]
    assert customer_balance(customer) == 0
    assert_customer_invariant(customer)


def test_us3_2_profile_balance(client, seller, customer, cash):
    inv = make_invoice(customer, seller, [visa_line("50000")])
    record_payment(
        customer,
        {"amount": "30000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "30000"}],
        seller,
    )
    client.force_login(seller)
    html = client.get(f"/customers/{customer.pk}/").content.decode()
    assert "৳20,000.00" in html
    assert client.get(f"/customers/{customer.pk}/ledger/").status_code == 200
