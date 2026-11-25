"""T097: derived invoice and line figures — Python and SQL agree."""

import datetime as dt
from decimal import Decimal as D

import pytest

from sales.models import Invoice, InvoiceLine
from sales.services import (
    approve_refund,
    record_payment,
    reissue_line,
    reject_refund,
    request_refund,
)
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db
FIELDS = [
    "subtotal",
    "discount_total",
    "reissue_total",
    "refund_reversal_total",
    "vat_amount",
    "total",
    "amount_settled",
    "balance_due",
    "status",
    "is_overdue",
]


def assert_same(invoice):
    python = invoice.totals
    sql = Invoice.objects.with_totals().get(pk=invoice.pk)
    for f in FIELDS:
        assert getattr(sql, f) == getattr(python, f), f
    for line in invoice.lines.all():
        a = line.amounts
        s = InvoiceLine.objects.with_amounts().get(pk=line.pk)
        for f in ["line_total", "current_total", "current_vendor_cost", "profit", "status"]:
            assert getattr(s, f) == getattr(a, f), f
    return python


def test_status_table(seller, approver, customer, abc, cash):
    draft = make_invoice(customer, seller, [ticket_line(abc), visa_line()], confirm=False)
    assert assert_same(draft).status == "DRAFT"
    inv = make_invoice(customer, seller, [ticket_line(abc), visa_line()])
    t = assert_same(inv)
    assert (t.total, t.balance_due, t.status) == (D("83000"), D("83000"), "UNPAID")
    record_payment(
        customer,
        {"amount": "50000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "50000"}],
        seller,
    )
    assert assert_same(inv).status == "PARTIALLY_PAID"
    record_payment(
        customer,
        {"amount": "33000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "33000"}],
        seller,
    )
    assert assert_same(inv).status == "PAID"
    ticket = inv.lines.get(service_type="AIR_TICKET")
    reissue_line(
        ticket, {"vendor_cost": "5000", "customer_charge": "6500", "reason": "Date change"}, seller
    )
    t = assert_same(inv)
    assert (t.total, t.balance_due, t.status) == (D("89500"), D("6500"), "PARTIALLY_PAID")
    assert InvoiceLine.objects.with_amounts().get(pk=ticket.pk).status == "REISSUED"


def test_refunded_and_rejected(seller, approver, customer, abc, cash):
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    record_payment(
        customer,
        {"amount": "80000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "80000"}],
        seller,
    )
    line = inv.lines.get()
    [refund] = request_refund(
        [line],
        {"reason": "Cancelled trip", "vendor_refund_amount": "65000", "refund_charge": "10000"},
        seller,
    )
    assert assert_same(inv).status == "PAID"
    assert InvoiceLine.objects.with_amounts().get(pk=line.pk).status == "REFUND_PENDING"
    reject_refund(refund, "No", approver)
    assert InvoiceLine.objects.with_amounts().get(pk=line.pk).status == "CONFIRMED"
    [refund] = request_refund(
        [line],
        {"reason": "Cancelled trip", "vendor_refund_amount": "65000", "refund_charge": "10000"},
        seller,
    )
    approve_refund(refund, approver)
    t = assert_same(inv)
    assert t.status == "REFUNDED" and t.total == D("10000")


def test_overdue(seller, customer, abc):
    inv = make_invoice(
        customer,
        seller,
        [visa_line()],
        issue_date=dt.date(2026, 11, 1),
        due_date=dt.date(2026, 11, 2),
    )
    assert assert_same(inv).is_overdue is True
