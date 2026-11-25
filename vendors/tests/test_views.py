"""T133: vendor views."""

import pytest

from core.constants import DataLevel, Module
from sales.tests.factories import make_invoice, ticket_line
from vendors.models import Vendor

pytestmark = pytest.mark.django_db
MANAGER = [
    "vendors.view_vendor",
    "vendors.add_vendor",
    "vendors.change_vendor",
    "vendors.add_vendorpayment",
    "vendors.settle_vendor_refund",
    "sales.view_cost_price",
]


def test_ledger_needs_cost_permission(client, make_user, abc):
    client.force_login(make_user(perms=["vendors.view_vendor"]))
    assert client.get(f"/vendors/{abc.pk}/").status_code == 404
    assert client.get("/vendors/dues/").status_code == 404
    assert client.get("/vendors/").status_code == 200


def test_create_with_opening_and_pages(client, make_user, seller, customer):
    manager = make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY})
    client.force_login(manager)
    response = client.post(
        "/vendors/new/",
        {
            "name": "XYZ Air",
            "vendor_type": "AIRLINE",
            "is_active": "on",
            "opening_direction": "MUSAFIR_OWES",
            "opening_amount": "100000",
            "opening_as_of": "2026-10-01",
        },
    )
    assert response.status_code == 302
    xyz = Vendor.objects.get(name="XYZ Air")
    inv = make_invoice(customer, seller, [ticket_line(xyz)])
    page = client.get(f"/vendors/{xyz.pk}/").content.decode()
    assert "৳1,72,000.00" in page and inv.number in page and f"/invoices/{inv.pk}/" in page
    assert "৳1,72,000.00" in client.get("/vendors/").content.decode()
    assert client.get("/vendors/dues/").status_code == 200
    from finance.tests.factories import MoneyAccountFactory

    bank = MoneyAccountFactory(kind="BANK")
    r = client.post(
        f"/vendors/{xyz.pk}/payments/new/",
        {
            "amount": "50000",
            "paid_on": "2026-11-24",
            "method": "BANK_TRANSFER",
            "paying_account": bank.pk,
            "reference": "TT-9",
        },
    )
    assert r.status_code == 302
    assert "৳1,22,000.00" in client.get(f"/vendors/{xyz.pk}/").content.decode()


def test_settle_page(client, make_user, seller, approver, customer, abc, cash):
    from sales.services import approve_refund, record_payment, request_refund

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
    approve_refund(refund, approver)
    client.force_login(make_user(perms=MANAGER))
    assert client.get(f"/vendors/refunds/{refund.pk}/settle/").status_code == 200
    client.post(
        f"/vendors/refunds/{refund.pk}/settle/", {"mode": "ADJUSTED", "settled_on": "2026-11-24"}
    )
    refund.refresh_from_db()
    assert refund.vendor_refund_status == "ADJUSTED"
