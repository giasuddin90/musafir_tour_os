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
    assert alert_vendor_dues() == 1
    Notification.objects.update(is_read=True)
    assert alert_vendor_dues() == 0
    assert Notification.objects.filter(user=accounts, kind="VENDOR_DUE").count() == 1
