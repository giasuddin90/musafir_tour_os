"""T132: dues list and alerts."""

import datetime as dt

import pytest

from core.models import Notification
from sales.tests.factories import make_invoice, ticket_line
from vendors.services import alert_vendor_dues, dues

pytestmark = pytest.mark.django_db


def test_dues_order_and_alert_once(make_user, seller, customer, abc, time_machine):
    accounts = make_user(perms=["vendors.add_vendorpayment"])
    time_machine.move_to("2026-11-24 09:00 +06:00")
    make_invoice(customer, seller, [ticket_line(abc, travel_date=dt.date(2026, 12, 30))])
    make_invoice(
        customer,
        seller,
        [ticket_line(abc, price="50000", cost="40000", travel_date=dt.date(2026, 11, 26))],
    )
    rows = dues()
    assert [r.due_date for r in rows] == [dt.date(2026, 11, 26), dt.date(2026, 12, 30)]
    assert [r.days_late for r in rows] == [0, 0]
    assert dues(today=dt.date(2026, 11, 29))[0].days_late == 3
    assert alert_vendor_dues() == 1
    Notification.objects.update(is_read=True)
    assert alert_vendor_dues() == 0
    assert Notification.objects.filter(user=accounts, kind="VENDOR_DUE").count() == 1


def _row(due, remaining):
    from vendors.services import DueRow

    return DueRow(vendor=None, line=None, due_date=due, amount=remaining, remaining=remaining)


def test_dues_summary_splits_overdue_soon_and_next():
    from decimal import Decimal

    from vendors.services import dues_summary

    today = dt.date(2026, 12, 9)
    rows = [
        _row(dt.date(2026, 11, 20), Decimal("100")),
        _row(dt.date(2026, 12, 8), Decimal("50")),
        _row(dt.date(2026, 12, 9), Decimal("30")),
        _row(dt.date(2026, 12, 16), Decimal("20")),
        _row(dt.date(2026, 12, 17), Decimal("10")),
    ]
    s = dues_summary(rows, today)
    assert (s.overdue_total, s.overdue_count) == (Decimal("150"), 2)
    assert s.due_soon_total == Decimal("50")  # today .. today + 7 days
    assert s.soon_until == dt.date(2026, 12, 16)
    assert s.next_due is rows[2]
    assert s.unpaid_total == Decimal("210") and s.count == 5
    assert (s.upcoming_total, s.upcoming_count) == (Decimal("60"), 3)  # today onwards


def test_dues_summary_empty():
    from vendors.services import dues_summary

    s = dues_summary([], dt.date(2026, 12, 9))
    assert s.count == 0 and s.next_due is None and not s.overdue_total


def test_dues_overview_totals_and_per_vendor(seller, approver, customer, abc, cash, time_machine):
    from decimal import Decimal

    from sales.services import approve_refund, record_payment, request_refund
    from vendors.services import dues_overview
    from vendors.tests.factories import VendorFactory

    other = VendorFactory(name="Sky Trip")
    time_machine.move_to("2026-11-01 10:00 +06:00")
    make_invoice(customer, seller, [ticket_line(abc, vendor_cost_due_date=dt.date(2026, 11, 20))])
    inv = make_invoice(
        customer, seller, [ticket_line(other, vendor_cost_due_date=dt.date(2026, 12, 12))]
    )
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
    approve_refund(refund, approver)

    o = dues_overview(dt.date(2026, 12, 9))
    assert o.summary.overdue_total == Decimal("72000") and o.summary.overdue_count == 1
    assert o.by_vendor[abc.pk].overdue_count == 1
    assert o.by_vendor[other.pk].next_due.due_date == dt.date(2026, 12, 12)
    assert (o.pending_refunds, o.pending_count) == (Decimal("65000"), 1)


def test_filter_dues_by_card():
    from decimal import Decimal

    from vendors.services import filter_dues

    today = dt.date(2026, 12, 9)
    rows = [
        _row(dt.date(2026, 11, 20), Decimal("100")),
        _row(dt.date(2026, 12, 9), Decimal("30")),
        _row(dt.date(2026, 12, 16), Decimal("20")),
        _row(dt.date(2026, 12, 17), Decimal("10")),
    ]
    assert filter_dues(rows, "", today) == rows
    assert filter_dues(rows, "unpaid", today) == rows
    assert filter_dues(rows, "upcoming", today) == rows[1:]
    assert filter_dues(rows, "overdue", today) == rows[:1]
    assert filter_dues(rows, "soon", today) == rows[1:3]
    assert filter_dues(rows, "refunds", today) == []
    assert filter_dues(rows, "junk", today) == rows
