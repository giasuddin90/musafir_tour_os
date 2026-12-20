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
    # The directory shows one amount: the pending dues card, never money per vendor.
    assert client.get("/vendors/").content.decode().count("৳") == 1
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
    assert "We owe" in html and "1 overdue" in html and "14 days" in html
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


CLEAR_ALL = (
    '<a class="btn btn-soft-primary" href="{href}">'
    '<i class="bi bi-x-lg" aria-hidden="true"></i> Clear all</a>'
)


def test_list_filters_by_name_and_type(client, make_user, seller, customer, time_machine):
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
    assert "overview" not in page.context and "due_tabs" not in page.context
    # Vendor dues has its own sidebar item; no second link beside "New vendor".
    assert 'class="btn btn-outline-secondary" href="/vendors/dues/"' not in page.content.decode()
    names = lambda r: [row["vendor"].name for row in r.context["rows"]]  # noqa: E731
    assert names(page) == ["Late Air", "Quiet Visa", "Soon Hotel"]
    assert names(client.get("/vendors/?q=late")) == ["Late Air"]
    assert names(client.get("/vendors/?type=HOTEL")) == ["Soon Hotel"]
    # The select already shows the filter; one rectangular "Clear all" button resets it, no chips.
    html = client.get("/vendors/?type=HOTEL").content.decode()
    assert CLEAR_ALL.format(href="/vendors/") in html and "mf-chips" not in html
    assert "Clear all" not in page.content.decode()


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


def test_dues_cards_filter_the_page(client, make_user, seller, customer, abc, time_machine):
    import datetime as dt

    time_machine.move_to("2026-12-09 09:00 +06:00")
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    late = make_invoice(customer, seller, [ticket_line(abc, travel_date=dt.date(2026, 12, 1))])
    soon = make_invoice(customer, seller, [ticket_line(abc, travel_date=dt.date(2026, 12, 12))])
    later = make_invoice(customer, seller, [ticket_line(abc, travel_date=dt.date(2027, 2, 1))])

    def page(query=""):
        response = client.get(f"/vendors/dues/{query}")
        assert response.status_code == 200
        return response.content.decode()

    everything = page()
    assert all(i.number in everything for i in (late, soon, later))
    assert 'id="refunds-h"' in everything and 'aria-current="true"' not in everything
    overdue = page("?show=overdue")
    assert late.number in overdue and soon.number not in overdue and later.number not in overdue
    # The other list stays on the page as a short preview.
    assert 'id="refunds-h"' in overdue and 'aria-current="true"' in overdue
    due_soon = page("?show=soon")
    assert soon.number in due_soon and late.number not in due_soon
    assert later.number not in due_soon
    refunds = page("?show=refunds")
    assert 'id="refunds-h"' in refunds and 'id="dues-h"' in refunds
    assert all(i.number in refunds for i in (late, soon, later))
    unpaid = page("?show=unpaid")
    assert all(i.number in unpaid for i in (late, soon, later)) and 'id="refunds-h"' in unpaid
    upcoming = page("?show=upcoming")
    assert late.number not in upcoming and soon.number in upcoming and later.number in upcoming
    # The active card is highlighted; the same "Clear all" button as the vendor list resets it.
    assert CLEAR_ALL.format(href="/vendors/dues/") in upcoming
    assert "Clear all" not in everything and "mf-chips" not in upcoming
    junk = page("?show=junk")
    assert all(i.number in junk for i in (late, soon, later)) and 'id="refunds-h"' in junk


def test_directory_has_no_vendor_money_and_shows_services(client, make_user, seller, customer, abc):
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    make_invoice(customer, seller, [ticket_line(abc)])
    page = client.get("/vendors/").content.decode()
    # Only the pending dues total; balances per vendor stay on the dues and vendor pages.
    assert "Vendor dues summary" not in page and "We owe" not in page and page.count("৳") == 1
    assert "Air ticket" in page and abc.name in page
    assert client.get("/vendors/?due=overdue").status_code == 200


def test_detail_shows_profile_services_then_money(client, make_user, seller, customer, abc):
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    abc.address = "Motijheel, Dhaka"
    abc.save()
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    page = client.get(f"/vendors/{abc.pk}/").content.decode()
    assert "Motijheel, Dhaka" in page and "Services supplied" in page and "Air ticket" in page
    assert page.index("Services supplied") < page.index("Unpaid dues") and inv.number in page
    assert f"/vendors/{abc.pk}/edit/" in page


def test_detail_puts_figures_between_profile_and_dues(
    client, make_user, seller, customer, abc, cash
):
    from decimal import Decimal

    from vendors.services import record_vendor_payment

    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    make_invoice(customer, seller, [ticket_line(abc), ticket_line(abc)])
    make_invoice(customer, seller, [ticket_line(abc)])
    record_vendor_payment(abc, {"amount": "15000", "paying_account": cash}, [], seller)
    response = client.get(f"/vendors/{abc.pk}/")
    page = response.content.decode()
    assert response.context["invoice_count"] == 2
    assert response.context["balance"].paid == Decimal("15000")
    assert "Invoices" in page and "Paid to vendor" in page and "৳15,000.00" in page
    assert (
        page.index("Services supplied") < page.index("Paid to vendor") < page.index("Unpaid dues")
    )
    assert page.index("Unpaid dues") < page.index("Refunds to come back") < page.index("Ledger")
    assert "Recent payments" not in page


def test_edit_returns_to_vendor_page(client, make_user, abc):
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    form = client.get(f"/vendors/{abc.pk}/edit/").content.decode()
    assert f'href="/vendors/{abc.pk}/"' in form
    response = client.post(
        f"/vendors/{abc.pk}/edit/",
        {"name": abc.name, "vendor_type": abc.vendor_type, "is_active": "on"},
    )
    assert response.status_code == 302 and response.url == f"/vendors/{abc.pk}/"


def test_dues_default_view_shows_first_ten_and_links_to_all(
    client, make_user, seller, customer, abc
):
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    for _ in range(11):
        make_invoice(customer, seller, [ticket_line(abc)])
    first = client.get("/vendors/dues/")
    assert len(first.context["dues"]) == 10 and "View all 11 unpaid costs" in first.content.decode()
    unpaid = client.get("/vendors/dues/?show=unpaid")
    assert len(unpaid.context["dues"]) == 10 and unpaid.context["page_obj"].has_next()
    assert len(client.get("/vendors/dues/?show=unpaid&page=2").context["dues"]) == 1
    refunds = client.get("/vendors/dues/?show=refunds")
    assert (
        len(refunds.context["dues"]) == 10
        and "View all 11 unpaid costs" in refunds.content.decode()
    )


def test_dues_default_view_caps_refunds(
    client, make_user, seller, approver, customer, abc, cash, monkeypatch
):
    from sales.services import approve_refund, record_payment, request_refund
    from vendors.views import DuesView

    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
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
    page = client.get("/vendors/dues/").content.decode()
    assert "Approved " in page and "View all 1 refund" not in page
    monkeypatch.setattr(DuesView, "PREVIEW_REFUNDS", 0)
    assert "View all 1 refund" in client.get("/vendors/dues/").content.decode()
    assert inv.number in client.get("/vendors/dues/?show=refunds").content.decode()
    unpaid = client.get("/vendors/dues/?show=unpaid").content.decode()
    assert "View all 1 refund" in unpaid and "ven-list__meta" not in unpaid


def test_dues_pie_shows_who_we_owe_for_the_costs_listed(
    client, make_user, seller, customer, abc, time_machine
):
    import datetime as dt

    from vendors.tests.factories import VendorFactory

    time_machine.move_to("2026-12-09 09:00 +06:00")
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    hotel = VendorFactory(name="Sea Hotel", vendor_type="HOTEL")
    make_invoice(customer, seller, [ticket_line(abc, travel_date=dt.date(2026, 12, 1))])
    make_invoice(customer, seller, [ticket_line(abc, travel_date=dt.date(2027, 2, 1))])
    make_invoice(
        customer, seller, [ticket_line(hotel, cost="30000", travel_date=dt.date(2027, 1, 5))]
    )

    page = client.get("/vendors/dues/")
    pie = page.context["owed_pie"]
    assert pie["labels"] == [abc.name, "Sea Hotel"] and pie["values"] == ["144000.00", "30000.00"]
    html = page.content.decode()
    assert 'data-module="chart" data-source="ven-owed-data" data-legend="off"' in html
    # The pie sits above the refunds; its names are in a collapsed list, not a legend.
    assert html.index('id="owed-h"') < html.index('id="refunds-h"')
    assert (
        '<details class="card-footer ven-foot ven-owed__more">' in html and "Show 2 vendors" in html
    )
    # The pie follows the costs filter: only the late ticket is overdue.
    overdue = client.get("/vendors/dues/?show=overdue").context["owed_pie"]
    assert overdue["labels"] == [abc.name] and overdue["values"] == ["72000.00"]
    # Nothing unpaid in the view: no pie card.
    assert 'id="owed-h"' not in client.get("/vendors/dues/?show=soon").content.decode()


def test_list_filters_by_status_and_service_and_counts(client, make_user, seller, customer):
    from vendors.tests.factories import VendorFactory

    air = VendorFactory(name="Sky Air")
    VendorFactory(name="Old Hotel", vendor_type="HOTEL", is_active=False)
    make_invoice(customer, seller, [ticket_line(air)])
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    names = lambda r: [row["vendor"].name for row in r.context["rows"]]  # noqa: E731

    page = client.get("/vendors/")
    assert page.context["counts"] == {
        "total": 2,
        "active": 1,
        "inactive": 1,
        "types": 2,
        "new": 2,
    }
    html = page.content.decode()
    assert "bi-airplane" in html and "bi-building" in html  # type tiles and service icons
    assert "2 added this month" in html and "1 inactive" in html
    # With the cost permission the third card is what Musafir still owes, linking to the dues.
    assert page.context["dues"].unpaid_total > 0 and 'href="/vendors/dues/"' in html
    assert names(client.get("/vendors/?status=active")) == ["Sky Air"]
    assert names(client.get("/vendors/?status=inactive")) == ["Old Hotel"]
    assert names(client.get("/vendors/?status=junk")) == ["Old Hotel", "Sky Air"]
    assert names(client.get("/vendors/?service=AIR_TICKET")) == ["Sky Air"]
    assert names(client.get("/vendors/?service=HOTEL")) == []
    html = client.get("/vendors/?status=active").content.decode()
    assert 'aria-current="true"' in html and "Clear all" in html


def test_list_rows_link_to_the_vendor_and_carry_a_row_menu(client, make_user, abc):
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    html = client.get("/vendors/").content.decode()
    assert f'data-href="/vendors/{abc.pk}/"' in html and 'data-module="row-link"' in html
    assert 'class="mf-menu' in html and f"/vendors/{abc.pk}/payments/new/" in html
    assert "Showing 1–1 of 1 vendor" in html
    # Without the cost permission there is no vendor page: no row link, no menu.
    client.force_login(make_user(perms=["vendors.view_vendor"]))
    page = client.get("/vendors/")
    html = page.content.decode()
    assert "data-href" not in html and 'class="mf-menu' not in html
    # Nor any dues: the third card counts inactive vendors instead.
    assert page.context["dues"] is None and "Inactive vendors" in html


def test_detail_pages_dues_and_ledger_by_ten(client, make_user, seller, customer, abc):
    client.force_login(make_user(perms=MANAGER, levels={Module.VENDORS: DataLevel.COMPANY}))
    for _ in range(11):
        make_invoice(customer, seller, [ticket_line(abc)])
    response = client.get(f"/vendors/{abc.pk}/")
    page = response.content.decode()
    assert len(response.context["page_obj"]) == 10 and response.context["page_obj"].has_next()
    assert len(response.context["dues"]) == 10 and response.context["dues_page"].has_next()
    # Dues and ledger page apart: each link keeps its own parameter and lands on its card.
    assert "?dues_page=2#dues" in page and "?page=2#ledger" in page
    assert 'data-module="show-more"' not in page.split('id="dues-h"')[1]
    second = client.get(f"/vendors/{abc.pk}/?dues_page=2&page=2")
    assert len(second.context["dues"]) == 1 and len(second.context["page_obj"]) >= 1
    assert second.context["summary"].count == 11
