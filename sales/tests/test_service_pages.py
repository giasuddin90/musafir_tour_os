"""Service page (defaults, sales figures, history) and the service form."""

from decimal import Decimal

import pytest

from core.constants import DataLevel, Module
from sales.forms import ServiceItemForm
from sales.services import service_sales
from sales.tests.conftest import SELLER_PERMS
from sales.tests.factories import ServiceItemFactory, make_invoice, ticket_line

pytestmark = pytest.mark.django_db


@pytest.fixture
def ticket(abc):
    return ServiceItemFactory(
        name="Air ticket",
        service_type="AIR_TICKET",
        default_price=Decimal("50000"),
        default_vendor=abc,
    )


def sell(customer, user, item, vendor, price="80000", qty=1, confirm=True):
    return make_invoice(
        customer,
        user,
        [ticket_line(vendor, price=price, service_item=item, quantity=qty)],
        confirm=confirm,
    )


def test_service_sales_counts_confirmed_invoices_only(seller, customer, ticket, abc):
    first = sell(customer, seller, ticket, abc, price="80000", qty=2)
    sell(customer, seller, ticket, abc, price="60000")
    sell(customer, seller, ticket, abc, confirm=False)
    sales = service_sales(ticket, seller)
    assert sales["invoices"] == 2 and sales["units"] == 3
    assert sales["sold"] == Decimal("220000.00")
    assert sales["average"] == Decimal("73333.33")
    assert sales["last_sold"] == first.issue_date
    assert len(sales["lines"]) == 2


def test_service_sales_with_nothing_sold(seller, ticket):
    sales = service_sales(ticket, seller)
    assert sales == {
        "invoices": 0,
        "units": 0,
        "sold": Decimal("0.00"),
        "average": None,
        "last_sold": None,
        "lines": [],
    }


def test_service_sales_only_counts_invoices_the_user_can_see(
    make_user, seller, customer, ticket, abc
):
    sell(customer, seller, ticket, abc)
    own = make_user(perms=SELLER_PERMS, levels={Module.SALES: DataLevel.OWN}, name="Own")
    assert service_sales(ticket, own)["invoices"] == 0
    assert service_sales(ticket, seller)["invoices"] == 1


def test_service_page_shows_defaults_sales_and_history(client, superadmin, customer, ticket, abc):
    invoice = sell(customer, superadmin, ticket, abc)
    ticket.default_price = Decimal("55000")
    ticket.save()
    client.force_login(superadmin)
    response = client.get(f"/settings/services/{ticket.pk}/")
    html = response.content.decode()
    assert response.status_code == 200
    assert "sales/settings/service_detail.html" in [t.name for t in response.templates]
    assert "৳55,000.00" in html and "ABC Consolidator" in html
    assert invoice.number in html and f"/invoices/{invoice.pk}/" in html
    assert f'href="/settings/services/{ticket.pk}/edit/"' in html
    assert f"/vendors/{abc.pk}/" in html
    titles = [e["title"] for e in response.context["history"]]
    assert titles == ["Edited", "Added"]
    assert "Default price" in response.context["history"][0]["text"]


def test_service_page_without_invoice_permission_hides_sales(client, make_user, ticket):
    client.force_login(make_user(perms=["sales.view_serviceitem"]))
    response = client.get(f"/settings/services/{ticket.pk}/")
    html = response.content.decode()
    assert response.status_code == 200 and response.context["sales"] is None
    assert "Latest sales" not in html
    assert "/edit/" not in html and "/vendors/" not in html


def test_service_page_needs_the_view_permission(client, make_user, ticket):
    client.force_login(make_user())
    assert client.get(f"/settings/services/{ticket.pk}/").status_code == 404


def test_unknown_service_is_404(client, superadmin):
    client.force_login(superadmin)
    assert client.get("/settings/services/999999/").status_code == 404


def test_edit_page_saves_and_returns_to_the_service(client, superadmin, ticket):
    client.force_login(superadmin)
    url = f"/settings/services/{ticket.pk}/edit/"
    response = client.get(url)
    assert "sales/settings/service_form.html" in [t.name for t in response.templates]
    assert f'href="/settings/services/{ticket.pk}/"' in response.content.decode()
    response = client.post(
        url,
        {"name": "Air ticket", "service_type": "AIR_TICKET", "default_price": "", "sort_order": 3},
    )
    assert response.status_code == 302 and response.url == f"/settings/services/{ticket.pk}/"
    ticket.refresh_from_db()
    assert ticket.default_price is None and ticket.default_vendor is None
    assert ticket.sort_order == 3 and not ticket.is_active


def test_edit_page_needs_the_change_permission(client, make_user, ticket):
    client.force_login(make_user(perms=["sales.view_serviceitem"]))
    assert client.get(f"/settings/services/{ticket.pk}/edit/").status_code == 404


def test_new_service_opens_its_page(client, superadmin):
    from sales.models import ServiceItem

    client.force_login(superadmin)
    response = client.post(
        "/settings/services/new/",
        {"name": "Visa fee", "service_type": "VISA", "sort_order": 0, "is_active": "on"},
    )
    assert response.url == f"/settings/services/{ServiceItem.objects.get().pk}/"


def test_form_offers_active_vendors_and_keeps_the_saved_one(ticket, abc):
    from vendors.tests.factories import VendorFactory

    VendorFactory(name="Old Agent", is_active=False)
    assert list(ServiceItemForm().fields["default_vendor"].queryset) == [abc]
    abc.is_active = False
    abc.save()
    assert list(ServiceItemForm(instance=ticket).fields["default_vendor"].queryset) == [abc]
