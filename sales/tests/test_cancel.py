"""T102: cancellation and draft rules."""

from decimal import Decimal as D

import pytest

from core.exceptions import DomainError
from sales.services import cancel_invoice, delete_draft, record_payment, save_draft
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db


def test_cancel_unpaid_with_vendor_charge(seller, customer, abc):
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    line = inv.lines.get()
    cancel_invoice(inv, "Customer changed plan", {line.pk: "1000"}, seller)
    inv.refresh_from_db()
    assert (
        inv.state == "CANCELLED"
        and inv.totals.status == "CANCELLED"
        and inv.totals.balance_due == 0
    )
    line.refresh_from_db()
    assert line.amounts.status == "CANCELLED" and line.amounts.profit == D("-1000")


def test_cannot_cancel_paid(seller, customer, cash):
    inv = make_invoice(customer, seller, [visa_line()])
    record_payment(
        customer,
        {"amount": "100", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "100"}],
        seller,
    )
    with pytest.raises(DomainError) as err:
        cancel_invoice(inv, "x", {}, seller)
    assert err.value.code == "CANCEL_NOT_ALLOWED"


def test_confirmed_not_editable_or_deletable(seller, customer):
    inv = make_invoice(customer, seller, [visa_line()])
    with pytest.raises(DomainError):
        save_draft({"customer": customer, "lines": [visa_line()]}, seller, invoice=inv)
    with pytest.raises(DomainError):
        delete_draft(inv, seller)
    draft = make_invoice(customer, seller, [visa_line()], confirm=False)
    delete_draft(draft, seller)
