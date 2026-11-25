"""T099: payments, allocations and customer credit."""

from decimal import Decimal as D

import pytest

from core.exceptions import DomainError
from customers.services import create_opening_balance
from sales.services import customer_credit, possible_duplicate_payments, record_payment
from sales.tests.factories import make_invoice, visa_line

pytestmark = pytest.mark.django_db


def pay(customer, user, amount, account, allocations, method="CASH", reference=""):
    return record_payment(
        customer,
        {"amount": amount, "method": method, "receiving_account": account, "reference": reference},
        allocations,
        user,
    )


def test_partial_and_receipt(seller, customer, bkash):
    inv = make_invoice(customer, seller, [visa_line("83000")])
    p = pay(
        customer,
        seller,
        "20000",
        bkash,
        [{"invoice": inv, "amount": "20000"}],
        method="BKASH",
        reference="8N7XYZ",
    )
    assert (
        p.number.startswith("RCP-")
        and inv.totals.balance_due == D("63000")
        and inv.totals.status == "PARTIALLY_PAID"
    )
    assert possible_duplicate_payments("BKASH", "8n7xyz")[0]["number"] == p.number


def test_reference_and_account_kind(seller, customer, cash, bkash):
    inv = make_invoice(customer, seller, [visa_line("1000")])
    with pytest.raises(DomainError) as err:
        pay(customer, seller, "100", bkash, [{"invoice": inv, "amount": "100"}], method="BKASH")
    assert err.value.code == "REFERENCE_REQUIRED"
    with pytest.raises(DomainError) as err:
        pay(
            customer,
            seller,
            "100",
            cash,
            [{"invoice": inv, "amount": "100"}],
            method="BKASH",
            reference="x",
        )
    assert err.value.code == "ACCOUNT_METHOD_MISMATCH"


def test_multi_invoice_overpayment_and_credit(seller, customer, cash):
    a = make_invoice(customer, seller, [visa_line("1000")])
    b = make_invoice(customer, seller, [visa_line("2000")])
    pay(
        customer,
        seller,
        "3500",
        cash,
        [{"invoice": a, "amount": "1000"}, {"invoice": b, "amount": "2000"}],
    )
    assert a.totals.status == "PAID" and b.totals.status == "PAID"
    assert customer_credit(customer) == D("500")
    c = make_invoice(customer, seller, [visa_line("300")])
    record_payment(
        customer,
        {"amount": "300", "method": "CUSTOMER_CREDIT"},
        [{"invoice": c, "amount": "300"}],
        seller,
    )
    assert c.totals.status == "PAID" and customer_credit(customer) == D("200")
    with pytest.raises(DomainError) as err:
        record_payment(
            customer,
            {"amount": "500", "method": "CUSTOMER_CREDIT"},
            [{"invoice": c, "amount": "500"}],
            seller,
        )
    assert err.value.code == "CREDIT_TOO_LOW"


def test_allocation_limits(seller, customer, cash):
    inv = make_invoice(customer, seller, [visa_line("1000")])
    with pytest.raises(DomainError):
        pay(customer, seller, "2000", cash, [{"invoice": inv, "amount": "1500"}])


def test_opening_balance_collectable(seller, customer, cash):
    opening = create_opening_balance(customer, "CUSTOMER_OWES", "5000", "2026-10-01", "", seller)
    pay(customer, seller, "5000", cash, [{"opening_balance": opening, "amount": "5000"}])
    with pytest.raises(DomainError):
        pay(customer, seller, "1", cash, [{"opening_balance": opening, "amount": "1"}])


def test_musafir_owes_opening_is_credit(seller, customer):
    create_opening_balance(customer, "MUSAFIR_OWES", "2000", "2026-10-01", "", seller)
    assert customer_credit(customer) == D("2000")
