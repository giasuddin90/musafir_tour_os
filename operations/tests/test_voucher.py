"""Vouchers (Feature Scope 003): hotel, tour and Umrah vouchers made from the operations case,
printed by staff and shared with the customer through a signed `/s/v/` link."""

from decimal import Decimal

import pytest
import time_machine
from django.urls import reverse

from core import sharing
from customers.tests.factories import TravellerFactory
from operations import services
from operations.models import ServiceCase
from sales.services import cancel_invoice, share_link
from sales.tests.factories import make_invoice, visa_line

pytestmark = pytest.mark.django_db

PASSPORT = "EB7654321"


def _line(service_type, description, details, travellers=()):
    return {
        "service_type": service_type,
        "description": description,
        "quantity": 1,
        "unit_price": Decimal("42000"),
        "discount": Decimal("0"),
        "details_raw": details,
        "travellers": list(travellers),
    }


@pytest.fixture
def traveller(customer):
    return TravellerFactory(
        customer=customer, full_name="Sample Traveller", passport_number=PASSPORT
    )


@pytest.fixture
def hotel_case(now, customer, seller, traveller):
    details = {
        "hotel": "Seagull Bay Resort (sample)",
        "city": "Cox's Bazar",
        "check_in": "2026-12-20",
        "check_out": "2026-12-23",
        "rooms": "2",
    }
    invoice = make_invoice(
        customer, seller, [_line("HOTEL", "Hotel booking", details, [traveller])]
    )
    case = ServiceCase.objects.get(invoice_line__invoice=invoice)
    case.reference = "SAMPLE-CONF-1042"
    case.save()
    return case


def _case(customer, seller, service_type, details):
    invoice = make_invoice(customer, seller, [_line(service_type, "Package", details)])
    return ServiceCase.objects.get(invoice_line__invoice=invoice)


def test_hotel_voucher_shows_the_stay_but_no_money_or_identity(client, hotel_case, officer):
    client.force_login(officer)
    response = client.get(reverse("operations:case-voucher", args=[hotel_case.pk]))
    assert response.status_code == 200
    assert "operations/print/voucher.html" in [t.name for t in response.templates]
    page = response.content.decode()
    for text in (
        "Hotel voucher",
        hotel_case.number,
        "Seagull Bay Resort (sample)",
        "Cox&#x27;s Bazar",
        "20 Dec 2026",
        "23 Dec 2026",
        "3 nights",
        "SAMPLE-CONF-1042",
        "Sample Traveller",
        "Rahman Family",
        "print.css",
    ):
        assert text in page, text
    for hidden in (PASSPORT, "42,000", "৳"):
        assert hidden not in page, hidden


@pytest.mark.parametrize(
    "service_type,details,title",
    [
        (
            "TOUR",
            {
                "package": "Bangkok & Pattaya (sample)",
                "start_date": "2027-01-05",
                "end_date": "2027-01-10",
            },
            "Tour voucher",
        ),
        (
            "HAJJ_UMRAH",
            {
                "package": "Umrah 14 days (sample)",
                "start_date": "2027-02-01",
                "end_date": "2027-02-14",
            },
            "Umrah voucher",
        ),
    ],
)
def test_tour_and_umrah_vouchers(
    client, now, customer, seller, officer, service_type, details, title
):
    case = _case(customer, seller, service_type, details)
    client.force_login(officer)
    page = client.get(reverse("operations:case-voucher", args=[case.pk])).content.decode()
    assert title in page and details["package"].replace("&", "&amp;") in page
    assert "05 Jan 2027" in page or "01 Feb 2027" in page


def test_other_services_have_no_voucher(client, now, customer, seller, officer):
    invoice = make_invoice(customer, seller, [visa_line()])
    case = ServiceCase.objects.get(invoice_line__invoice=invoice)
    assert not services.has_voucher(case)
    client.force_login(officer)
    assert client.get(reverse("operations:case-voucher", args=[case.pk])).status_code == 404


def test_cancelled_booking_has_no_voucher(client, hotel_case, seller, officer):
    token = services.voucher_token(hotel_case)
    cancel_invoice(hotel_case.invoice_line.invoice, "Plans changed (sample)", {}, seller)
    hotel_case.refresh_from_db()
    assert not services.has_voucher(hotel_case)
    client.force_login(officer)
    assert client.get(reverse("operations:case-voucher", args=[hotel_case.pk])).status_code == 404
    client.logout()
    assert client.get(reverse("operations:share-voucher", args=[token])).status_code == 404


def test_voucher_needs_permission_and_scope(client, hotel_case, make_user):
    url = reverse("operations:case-voucher", args=[hotel_case.pk])
    client.force_login(make_user())  # no operations permission
    assert client.get(url).status_code == 404
    outsider = make_user(perms=["operations.view_servicecase"])  # own scope, not the owner
    client.force_login(outsider)
    assert client.get(url).status_code == 404


def test_shared_voucher_page_is_private_and_expires(client, hotel_case):
    url = reverse("operations:share-voucher", args=[services.voucher_token(hotel_case)])
    response = client.get(url)
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    assert "noindex" in response["X-Robots-Tag"]
    page = response.content.decode()
    assert "Seagull Bay Resort (sample)" in page and PASSPORT not in page
    assert "operations/public/voucher.html" in [t.name for t in response.templates]
    assert client.get(url[:-3] + "xx/").status_code == 404
    receipt_kind = sharing.sign("r", hotel_case.pk)  # a token of another kind
    assert client.get(reverse("operations:share-voucher", args=[receipt_kind])).status_code == 404
    with time_machine.travel("2027-02-01 10:00 +06:00"):
        assert client.get(url).status_code == 404


def test_old_share_links_still_open(client, now, customer, seller):
    invoice = make_invoice(customer, seller, [visa_line()])
    path = "/s/" + share_link(invoice).split("/s/", 1)[1]
    assert client.get(path).status_code == 200
    assert sharing.unsign("i", path.split("/")[3]) == str(invoice.pk)
    assert sharing.unsign("r", path.split("/")[3]) is None


def test_send_voucher_link(client, hotel_case, officer):
    from core.seed import seed_templates
    from messaging.models import OutboundMessage

    seed_templates()
    client.force_login(officer)
    response = client.post(
        reverse("operations:case-voucher-share", args=[hotel_case.pk]), {"send_email": "on"}
    )
    assert response.status_code == 302
    message = OutboundMessage.objects.get()
    assert "/s/v/" in message.rendered_body and "hotel voucher" in message.rendered_body
    assert hotel_case.events.filter(text__startswith="Hotel voucher sent").exists()


def test_case_page_offers_voucher_only_where_it_exists(
    client, hotel_case, officer, customer, seller
):
    client.force_login(officer)
    page = client.get(reverse("operations:case-detail", args=[hotel_case.pk])).content.decode()
    assert reverse("operations:case-voucher", args=[hotel_case.pk]) in page
    visa = ServiceCase.objects.get(
        invoice_line__invoice=make_invoice(customer, seller, [visa_line()])
    )
    page = client.get(reverse("operations:case-detail", args=[visa.pk])).content.decode()
    assert "voucher/" not in page


def test_demo_seed_adds_one_sample_voucher_of_each_kind(now):
    from io import StringIO

    from django.core.management import call_command

    call_command("seed_release1", "--demo", stdout=StringIO())
    cases = ServiceCase.objects.filter(reference__startswith="SAMPLE-CONF-")
    assert sorted(cases.values_list("service_type", flat=True)) == ["HAJJ_UMRAH", "HOTEL", "TOUR"]
    for case in cases:
        assert services.has_voucher(case) and "(sample)" in services.voucher_context(case)["place"]
