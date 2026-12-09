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


def test_detail_shows_balance_overdue_and_credit(client, make_user, seller, customer, time_machine):
    import datetime as dt
    from decimal import Decimal

    from vendors.models import VendorOpeningBalance
    from vendors.tests.factories import VendorFactory

    time_machine.move_to("2026-11-01 10:00 +06:00")
    owed = VendorFactory(name="Al Haramain", default_payment_days=14)
    make_invoice(customer, seller, [ticket_line(owed, vendor_cost_due_date=dt.date(2026, 11, 20))])
    time_machine.move_to("2026-12-09 10:00 +06:00")
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    page = client.get(f"/vendors/{owed.pk}/")
    assert page.status_code == 200
    assert "vendors/vendor_detail.html" in [t.name for t in page.templates]
    html = page.content.decode()
    assert "We owe" in html and "Overdue" in html and "14 days" in html
    assert page.context["summary"].overdue_total == Decimal("72000")

    credit = VendorFactory(name="Biman", is_active=False)
    VendorOpeningBalance.objects.create(
        vendor=credit,
        direction="VENDOR_OWES",
        amount=Decimal("94000"),
        as_of_date=dt.date(2026, 10, 1),
        created_by=seller,
    )
    html = client.get(f"/vendors/{credit.pk}/").content.decode()
    assert "Vendor owes us" in html and "৳94,000.00" in html and "Inactive" in html


def test_list_summary_and_due_tabs(client, make_user, seller, customer, time_machine):
    import datetime as dt

    from vendors.tests.factories import VendorFactory

    late = VendorFactory(name="Late Air")
    soon = VendorFactory(name="Soon Hotel", vendor_type="HOTEL")
    VendorFactory(name="Quiet Visa", vendor_type="VISA_PARTNER")
    time_machine.move_to("2026-11-01 10:00 +06:00")
    make_invoice(customer, seller, [ticket_line(late, vendor_cost_due_date=dt.date(2026, 11, 20))])
    make_invoice(customer, seller, [ticket_line(soon, vendor_cost_due_date=dt.date(2026, 12, 12))])
    time_machine.move_to("2026-12-09 10:00 +06:00")
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))

    page = client.get("/vendors/")
    assert page.context["overview"].summary.overdue_count == 1
    assert [t["count"] for t in page.context["due_tabs"]] == [3, 2, 1]
    names = lambda r: [row["vendor"].name for row in r.context["rows"]]  # noqa: E731
    assert names(client.get("/vendors/?due=open")) == ["Late Air", "Soon Hotel"]
    assert names(client.get("/vendors/?due=overdue")) == ["Late Air"]
    assert names(client.get("/vendors/?type=HOTEL")) == ["Soon Hotel"]
    html = client.get("/vendors/?type=HOTEL").content.decode()
    assert "Clear all" in html


def test_list_without_cost_permission_hides_money(client, make_user, abc):
    client.force_login(make_user(perms=["vendors.view_vendor"]))
    page = client.get("/vendors/?due=overdue")
    assert page.status_code == 200
    assert "overview" not in page.context and "৳" not in page.content.decode()


def test_form_pages_render_sections(client, make_user, seller, approver, customer, abc, cash):
    from sales.services import approve_refund, record_payment, request_refund

    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    page = client.get("/vendors/new/")
    assert page.status_code == 200 and "Opening balance" in page.content.decode()
    assert "Opening balance" not in client.get(f"/vendors/{abc.pk}/edit/").content.decode()

    inv = make_invoice(customer, seller, [ticket_line(abc)])
    page = client.get(f"/vendors/{abc.pk}/payments/new/")
    assert page.context["summary"].unpaid_total == 72000
    assert f'name="alloc_{inv.lines.get().pk}"' in page.content.decode()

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
    html = client.get(f"/vendors/refunds/{refund.pk}/settle/").content.decode()
    assert "Settle vendor refund" in html and inv.number in html
