"""The service list (Feature Scope 002): a picked service fills in its price, vendor and name."""

from decimal import Decimal
from io import StringIO

import pytest

from core.constants import ServiceType
from sales.forms import LineForm
from sales.models import Invoice, ServiceItem
from sales.tests.factories import ServiceItemFactory

pytestmark = pytest.mark.django_db


def line_data(**extra):
    data = {
        "service_type": "VISA",
        "description": "",
        "quantity": "1",
        "unit_price": "",
        "discount": "0",
        "vendor": "",
        "country": "Saudi Arabia",
        "visa_type": "Umrah",
    }
    data.update(extra)
    return data


@pytest.fixture
def umrah(abc):
    return ServiceItemFactory(
        name="Umrah package",
        service_type="HAJJ_UMRAH",
        default_price=Decimal("185000"),
        default_vendor=abc,
    )


def test_blank_price_takes_the_service_defaults(customer, umrah, abc):
    form = LineForm(line_data(service_item=umrah.pk), customer=customer, show_cost=True)
    assert form.is_valid(), form.errors
    data = form.line_data()
    assert data["unit_price"] == Decimal("185000")
    assert data["vendor"] == abc
    assert data["description"] == "Umrah package"


def test_typed_price_vendor_and_description_are_kept(customer, umrah):
    from vendors.tests.factories import VendorFactory

    other = VendorFactory(name="Other Agent")
    form = LineForm(
        line_data(
            service_item=umrah.pk,
            unit_price="170000",
            vendor=other.pk,
            description="Umrah 14 nights",
        ),
        customer=customer,
    )
    assert form.is_valid(), form.errors
    data = form.line_data()
    assert (data["unit_price"], data["vendor"], data["description"]) == (
        Decimal("170000"),
        other,
        "Umrah 14 nights",
    )


def test_typed_price_with_blank_vendor_stays_a_direct_service(customer, umrah):
    """Staff who type a price and clear the vendor mean a direct service: no vendor is added."""
    form = LineForm(line_data(service_item=umrah.pk, unit_price="170000"), customer=customer)
    assert form.is_valid(), form.errors
    assert form.line_data()["vendor"] is None


def test_service_without_a_default_price_needs_a_price(customer):
    hotel = ServiceItemFactory(name="Hotel booking", service_type="HOTEL")
    form = LineForm(line_data(service_item=hotel.pk), customer=customer)
    assert not form.is_valid()
    assert "no default price" in form.errors["unit_price"][0]


def test_no_service_needs_a_price_and_a_description(customer):
    form = LineForm(line_data(), customer=customer)
    assert not form.is_valid()
    assert set(form.errors) >= {"unit_price", "description"}


def test_inactive_default_vendor_is_not_filled_in(customer, abc):
    abc.is_active = False
    abc.save()
    item = ServiceItemFactory(
        name="Air ticket", service_type="AIR_TICKET", default_price=45000, default_vendor=abc
    )
    form = LineForm(line_data(service_item=item.pk), customer=customer)
    assert form.is_valid(), form.errors
    assert form.line_data()["vendor"] is None


def test_invoice_form_sends_the_price_list_to_the_page(client, seller, customer, umrah, abc):
    free = ServiceItemFactory(name="Free consultation", service_type="OTHER", default_price=0)
    client.force_login(seller)
    response = client.get(f"/invoices/new/?customer={customer.pk}")
    rows = {row["id"]: row for row in response.context["services_json"]}
    assert rows[umrah.pk] == {
        "id": umrah.pk,
        "name": "Umrah package",
        "type": "HAJJ_UMRAH",
        "price": "185000.00",
        "vendor": str(abc.pk),
    }
    assert rows[free.pk]["price"] == "0.00" and rows[free.pk]["vendor"] == ""
    assert 'id="service-list"' in response.content.decode()


def test_invoice_saved_without_javascript_uses_the_defaults(client, seller, customer, umrah, abc):
    client.force_login(seller)
    response = client.post(
        "/invoices/new/",
        {
            "customer": str(customer.pk),
            "action": "draft",
            "issue_date": "2026-11-24",
            "due_date": "2026-11-30",
            "lines-TOTAL_FORMS": "1",
            "lines-INITIAL_FORMS": "0",
            "lines-MIN_NUM_FORMS": "1",
            "lines-MAX_NUM_FORMS": "1000",
            **{f"lines-0-{k}": v for k, v in line_data(service_item=umrah.pk).items()},
            "lines-0-service_type": "HAJJ_UMRAH",
            "lines-0-package": "Umrah 10 nights",
        },
    )
    assert response.status_code == 302, response.context and response.context["formset"].errors
    line = Invoice.objects.get().lines.get()
    assert (line.service_item, line.unit_price, line.vendor, line.description) == (
        umrah,
        Decimal("185000.00"),
        abc,
        "Umrah package",
    )


def test_demo_seed_prices_every_service_type(settings, tmp_path):
    from django.core.management import call_command

    settings.BASE_DIR = tmp_path
    call_command("seed_release1", "--demo", stdout=StringIO())
    items = ServiceItem.objects.select_related("default_vendor")
    types = {item.service_type for item in items}
    assert types >= set(ServiceType.values) - {ServiceType.OTHER}
    for item in items:
        assert item.default_price and item.default_price > 0, item
        assert item.default_vendor is not None, item
    # Running it again adds nothing.
    count = items.count()
    call_command("seed_release1", "--demo", stdout=StringIO())
    assert ServiceItem.objects.count() == count
