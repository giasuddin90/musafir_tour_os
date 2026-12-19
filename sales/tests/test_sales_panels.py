"""Sales blocks on other pages and the service list: card rows, money in `bdt`, clear links."""

from decimal import Decimal

import pytest

from crm.models import Lead
from sales.tests.factories import ServiceItemFactory, make_invoice, ticket_line

pytestmark = pytest.mark.django_db


def test_service_list_shows_prices_as_money_and_names_as_links(client, superadmin, abc):
    item = ServiceItemFactory(
        name="Umrah package",
        service_type="HAJJ_UMRAH",
        default_price=Decimal("185000"),
        default_vendor=abc,
    )
    client.force_login(superadmin)
    html = client.get("/settings/services/").content.decode()
    assert "৳1,85,000.00" in html and "185000.00" not in html
    assert f'href="/settings/services/{item.pk}/"' in html and "ven-directory" in html
    assert 'data-label="Default price"' in html


def test_service_list_rows_have_an_edit_button(client, superadmin, abc):
    item = ServiceItemFactory(name="Umrah package", service_type="HAJJ_UMRAH")
    client.force_login(superadmin)
    html = client.get("/settings/services/").content.decode()
    assert 'aria-label="Edit Umrah package"' in html
    assert f'href="/settings/services/{item.pk}/edit/"' in html
    assert f'data-href="/settings/services/{item.pk}/"' in html


def test_service_list_without_edit_permission_shows_no_edit_links(client, make_user):
    item = ServiceItemFactory(name="Umrah package", service_type="HAJJ_UMRAH")
    client.force_login(make_user(perms=["sales.view_serviceitem"]))
    response = client.get("/settings/services/")
    html = response.content.decode()
    assert response.status_code == 200 and "Umrah package" in html
    assert f'href="/settings/services/{item.pk}/"' in html  # the service page is still open
    assert f"/settings/services/{item.pk}/edit/" not in html and "Add service" not in html


def test_service_list_without_view_permission_is_404(client, make_user):
    client.force_login(make_user())
    assert client.get("/settings/services/").status_code == 404


def test_service_list_counts_and_filters(client, superadmin, abc):
    from vendors.tests.factories import VendorFactory

    other = VendorFactory(name="Other Agent")
    ServiceItemFactory(name="Air ticket", service_type="AIR_TICKET", default_vendor=abc)
    ServiceItemFactory(name="Hotel booking", service_type="HOTEL", default_vendor=other)
    ServiceItemFactory(name="Tour package", service_type="TOUR", is_active=False)
    client.force_login(superadmin)

    def names(query=""):
        ctx = client.get(f"/settings/services/{query}").context
        return ctx, [row["obj"].name for row in ctx["rows"]]

    ctx, listed = names()
    assert ctx["counts"] == {"total": 3, "active": 2, "inactive": 1}
    assert list(ctx["vendors"]) == [(abc.pk, abc.name), (other.pk, "Other Agent")]
    assert not ctx["filtered"] and len(listed) == 3
    ctx, listed = names("?status=inactive")
    assert listed == ["Tour package"] and ctx["filtered"]
    assert ctx["counts"]["total"] == 3  # the cards count before the filters
    assert names(f"?vendor={other.pk}")[1] == ["Hotel booking"]
    assert names("?q=air")[1] == ["Air ticket"]
    ctx, listed = names("?status=bogus&vendor=x")
    assert len(listed) == 3 and not ctx["filtered"]


def test_service_list_filter_that_matches_nothing_says_so(client, superadmin):
    ServiceItemFactory(name="Air ticket", service_type="AIR_TICKET")
    client.force_login(superadmin)
    html = client.get("/settings/services/?q=zzz").content.decode()
    assert "No services match these filters" in html


def test_service_form_explains_the_defaults(client, superadmin):
    client.force_login(superadmin)
    html = client.get("/settings/services/new/").content.decode()
    assert "Picked on an invoice line" in html and "Invoice line defaults" in html


def test_customer_bookings_are_card_rows_with_money(client, superadmin, customer, abc):
    inv = make_invoice(customer, superadmin, [ticket_line(abc)])
    client.force_login(superadmin)
    html = client.get(f"/customers/{customer.pk}/?tab=bookings").content.decode()
    assert "cust-bookings" in html and 'data-label="Travel"' in html
    assert inv.number in html


def test_lead_panel_lists_invoices_as_rows(client, superadmin, customer, abc):
    lead = Lead.objects.create(
        contact_name="Rahim",
        source_id="PHONE",
        service="VISA",
        owner=superadmin,
        customer=customer,
    )
    inv = make_invoice(customer, superadmin, [ticket_line(abc)], lead=lead)
    client.force_login(superadmin)
    html = client.get(f"/leads/{lead.pk}/").content.decode()
    assert "lead-sales" in html and "Balance due" in html
    assert f'href="/invoices/{inv.pk}/"' in html
