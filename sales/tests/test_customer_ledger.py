"""T105: customer ledger rows and signs (research R18) + invariants."""

import datetime as dt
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


def test_customer_balances_match_each_ledger(
    seller, approver, customer, abc, cash, branch, django_assert_max_num_queries
):
    """The list pane's bulk balances equal each customer's own ledger sum."""
    from customers.tests.factories import CustomerFactory

    from sales.services import customer_balances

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
    pay_out_customer_refund(
        customer, D("20000"), {"method": "CASH", "paying_account": cash}, seller, refund
    )

    other = CustomerFactory(branch=branch, owner=seller)
    create_opening_balance(other, "MUSAFIR_OWES", "2000", "2026-01-01", "", seller)
    a = make_invoice(other, seller, [visa_line("1000")])
    record_payment(
        other,
        {"amount": "1500", "method": "CASH", "receiving_account": cash},
        [{"invoice": a, "amount": "1000"}],
        seller,
    )
    b = make_invoice(other, seller, [visa_line("500")])
    record_payment(
        other,
        {"amount": "500", "method": "CUSTOMER_CREDIT"},
        [{"invoice": b, "amount": "500"}],
        seller,
    )
    cancel_invoice(make_invoice(other, seller, [ticket_line(abc)]), "plan changed", {}, seller)
    make_invoice(other, seller, [visa_line("7000")], confirm=False)
    pending = make_invoice(other, seller, [visa_line("3000")])
    request_refund(
        [pending.lines.get()],
        {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "0"},
        seller,
    )

    untouched = CustomerFactory(branch=branch, owner=seller)
    people = [customer, other, untouched]
    with django_assert_max_num_queries(8):
        balances = customer_balances(people)
    assert balances == {c.pk: customer_balance(c) for c in people}
    assert balances[customer.pk] == D("-48500")
    assert balances[other.pk] == D("1000")
    assert balances[untouched.pk] == 0
    assert customer_balances([]) == {}


def test_customer_invoice_summary_counts_overdue(seller, customer):
    """The profile's balance tile says how much of the balance is past due."""
    from django.utils import timezone

    from sales.services import customer_invoice_summary

    today = timezone.localdate()
    make_invoice(
        customer,
        seller,
        [visa_line("5000")],
        issue_date=today - dt.timedelta(days=40),
        due_date=today - dt.timedelta(days=10),
    )
    make_invoice(customer, seller, [visa_line("2000")])
    summary = customer_invoice_summary(customer)
    assert summary["outstanding"] == D("7000")
    assert summary["overdue"] == D("5000")
    assert summary["overdue_count"] == 1


def test_list_and_profile_show_balance_words(client, seller, customer):
    """List rows carry the balance; the profile says what is overdue in words."""
    from django.utils import timezone

    today = timezone.localdate()
    make_invoice(
        customer,
        seller,
        [visa_line("5000")],
        issue_date=today - dt.timedelta(days=40),
        due_date=today - dt.timedelta(days=10),
    )
    client.force_login(seller)
    listing = client.get("/customers/").content.decode()
    assert "৳5,000.00" in listing and "due" in listing
    profile = client.get(f"/customers/{customer.pk}/").content.decode()
    assert "৳5,000.00 overdue" in profile


def test_ledger_totals_split_charges_from_credits(seller, customer, cash):
    """Charged and paid-or-credited totals add up to the balance shown on the ledger page."""
    from sales.services import ledger_totals

    create_opening_balance(customer, "CUSTOMER_OWES", "1000", "2026-01-01", "", seller)
    inv = make_invoice(customer, seller, [visa_line("50000")])
    record_payment(
        customer,
        {"amount": "30000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "30000"}],
        seller,
    )
    totals = ledger_totals(customer_ledger_rows(customer))
    assert totals == {
        "charged": D("51000"),
        "credited": D("30000"),
        "balance": D("21000"),
    }
    assert ledger_totals([]) == {"charged": 0, "credited": 0, "balance": 0}


def test_ledger_page_shows_totals_and_credit_in_words(client, seller, customer, cash):
    """The ledger page leads with the balance and marks money owed to the customer as Cr."""
    inv = make_invoice(customer, seller, [visa_line("1000")])
    record_payment(
        customer,
        {"amount": "1500", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "1000"}],
        seller,
    )
    client.force_login(seller)
    html = client.get(f"/customers/{customer.pk}/ledger/").content.decode()
    assert "We owe the customer" in html
    assert "Total charged" in html and "৳1,000.00" in html
    assert "Cr</abbr>" in html
