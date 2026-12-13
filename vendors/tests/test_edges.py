"""Refusal and edge branches of vendor money services."""

import datetime as dt
from decimal import Decimal as D

import pytest

from core.exceptions import DomainError
from finance.tests.factories import MoneyAccountFactory
from sales.services import approve_refund, record_payment, request_refund
from sales.tests.factories import make_invoice, ticket_line
from vendors import services as v

pytestmark = pytest.mark.django_db


def codes(fn, *a, **kw):
    with pytest.raises(DomainError) as err:
        fn(*a, **kw)
    return err.value.code


def test_create_without_opening(seller):
    vendor = v.create_vendor({"name": "No Opening", "vendor_type": "HOTEL"}, {"amount": ""}, seller)
    assert v.vendor_balance(vendor).owed == 0


def test_payment_refusals_and_user_without_staff_profile(seller, customer, abc, make_user):
    bank = MoneyAccountFactory(kind="BANK")
    assert codes(v.record_vendor_payment, abc, {"amount": "0"}, [], seller) == "AMOUNT_INVALID"
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    line = inv.lines.get()
    assert (
        codes(
            v.record_vendor_payment,
            abc,
            {"amount": "10", "method": "BANK_TRANSFER", "paying_account": bank, "reference": "x"},
            [{"line": line, "amount": "20"}],
            seller,
        )
        == "ALLOCATION_TOO_HIGH"
    )
    v.record_vendor_payment(
        abc,
        {"amount": "10", "method": "BANK_TRANSFER", "paying_account": bank, "reference": "x"},
        [{"line": line.pk, "amount": "0"}],
        seller,
    )
    homeless = make_user()
    homeless.staff_profile.delete()
    homeless = type(homeless).objects.get(pk=homeless.pk)
    payment = v.record_vendor_payment(
        abc,
        {"amount": "5", "method": "CASH", "paying_account": MoneyAccountFactory(kind="CASH")},
        [],
        homeless,
    )
    assert payment.number.startswith("VPY-")


def test_dues_with_openings_and_fully_paid_lines(seller, customer, abc):
    from vendors.models import VendorOpeningBalance

    VendorOpeningBalance.objects.create(
        vendor=abc,
        direction="VENDOR_OWES",
        amount=D("1000"),
        as_of_date=dt.date(2026, 1, 1),
        created_by=seller,
    )
    inv = make_invoice(customer, seller, [ticket_line(abc, price="5000", cost="4000")])
    bank = MoneyAccountFactory(kind="BANK")
    v.record_vendor_payment(
        abc,
        {"amount": "4000", "method": "BANK_TRANSFER", "paying_account": bank, "reference": "r"},
        [{"line": inv.lines.get(), "amount": "4000"}],
        seller,
    )
    assert v.dues(abc) == []
    other = v.create_vendor(
        {"name": "Owed", "vendor_type": "HOTEL"},
        {"direction": "MUSAFIR_OWES", "amount": "500", "as_of_date": dt.date(2026, 1, 1)},
        seller,
    )
    make_invoice(
        customer,
        seller,
        [ticket_line(other, price="5000", cost="4000", travel_date=dt.date(2027, 1, 1))],
    )
    v.record_vendor_payment(
        other,
        {"amount": "1000", "method": "BANK_TRANSFER", "paying_account": bank, "reference": "q"},
        [],
        seller,
    )
    [row] = v.dues(other)
    assert row.remaining == D("3500")
    assert v.dues(other, within_days=1, today=dt.date(2026, 11, 1)) == []


def test_settle_refusals(seller, approver, customer, abc, cash, make_user):
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    record_payment(
        customer,
        {"amount": "80000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "80000"}],
        seller,
    )
    [refund] = request_refund(
        [inv.lines.get()],
        {"reason": "x", "vendor_refund_amount": "100", "refund_charge": "0"},
        seller,
    )
    approve_refund(refund, approver)
    assert codes(v.settle_vendor_refund, refund, "ADJUSTED", {}, make_user()) == "FORBIDDEN"
    manager = make_user(perms=["vendors.settle_vendor_refund"])
    assert codes(v.settle_vendor_refund, refund, "BOGUS", {}, manager) == "INVALID_MODE"


def test_alert_without_recipients(seller, customer, abc, time_machine):
    time_machine.move_to("2026-11-24 09:00 +06:00")
    make_invoice(customer, seller, [ticket_line(abc, travel_date=dt.date(2026, 11, 25))])
    assert v.alert_vendor_dues() == 0
