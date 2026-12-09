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
    assert f'href="/settings/services/{item.pk}/"' in html and "mf-settings-list" in html
    assert 'data-label="Default price"' in html


def test_service_form_explains_the_defaults(client, superadmin):
    client.force_login(superadmin)
    html = client.get("/settings/services/new/").content.decode()
    assert "Picked on an invoice line" in html


def test_customer_bookings_are_card_rows_with_money(client, superadmin, customer, abc):
    inv = make_invoice(customer, superadmin, [ticket_line(abc)])
    client.force_login(superadmin)
    html = client.get(f"/customers/{customer.pk}/?tab=bookings").content.decode()
    assert "cust-bookings" in html and 'data-label="Travel"' in html
    assert inv.number in html


def test_lead_panel_lists_invoices_as_rows(client, superadmin, customer, branch, abc):
    lead = Lead.objects.create(
        contact_name="Rahim",
        source_id="PHONE",
        service="VISA",
        owner=superadmin,
        branch=branch,
        customer=customer,
    )
    inv = make_invoice(customer, superadmin, [ticket_line(abc)], lead=lead)
    client.force_login(superadmin)
    html = client.get(f"/leads/{lead.pk}/").content.decode()
    assert "lead-sales" in html and "Balance due" in html
    assert f'href="/invoices/{inv.pk}/"' in html
