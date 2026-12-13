"""Printed documents and share pages carry the company details (Feature Scope 001)."""

from decimal import Decimal as D

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from company.models import CompanyProfile
from sales.services import pay_out_customer_refund, record_payment, share_link
from sales.tests.conftest import SELLER_PERMS
from sales.tests.factories import make_invoice, visa_line

pytestmark = pytest.mark.django_db

# SAMPLE numbers, made up for the tests.
LICENCE = "TL-SAMPLE-000111"
IATA = "IATA-SAMPLE-0001"
ATAB = "ATAB-SAMPLE-0001"


@pytest.fixture
def profile(db):
    profile = CompanyProfile.load()
    profile.name = "Musafir Tours"
    profile.address = "Head office, Sample Road, Dhaka"
    profile.phone = "+8801700000000"
    profile.email = "info@musafir.test"
    profile.website = "https://musafir.test"
    profile.trade_licence_no = LICENCE
    profile.iata_code = IATA
    profile.atab_no = ATAB
    profile.save()
    return profile


@pytest.fixture
def documents(profile, seller, customer, cash, make_user):
    """An invoice, its receipt and a refund note."""
    invoice = make_invoice(customer, seller, [visa_line()])
    payment = record_payment(
        customer,
        {"amount": "5000", "method": "CASH", "receiving_account": cash},
        [{"invoice": invoice, "amount": "3000"}],
        seller,
    )
    cashier = make_user(perms=SELLER_PERMS, name="Cashier")
    payout = pay_out_customer_refund(
        customer, D("2000"), {"method": "CASH", "paying_account": cash}, cashier
    )
    return {"invoice": invoice, "payment": payment, "payout": payout, "cashier": cashier}


def _share_path(document):
    return "/s/" + share_link(document).split("/s/", 1)[1]


def _company_details(html):
    for text in (
        "Musafir Tours",
        "Head office, Sample Road, Dhaka",
        "+8801700000000",
        "info@musafir.test",
        "https://musafir.test",
        LICENCE,
        IATA,
        ATAB,
    ):
        assert text in html, text
    assert "logo/musafir-logo.png" in html


def test_invoice_print_and_share_page(client, documents, seller):
    invoice = documents["invoice"]
    client.force_login(seller)
    for path in (reverse("sales:invoice-print", args=[invoice.pk]), _share_path(invoice)):
        html = client.get(path).content.decode()
        _company_details(html)
        assert invoice.number in html


def test_receipt_print_and_share_page(client, documents, seller):
    payment = documents["payment"]
    client.force_login(seller)
    for path in (reverse("sales:receipt-print", args=[payment.pk]), _share_path(payment)):
        html = client.get(path).content.decode()
        _company_details(html)
        assert payment.number in html


def test_refund_note_print_and_share_page(client, documents):
    payout = documents["payout"]
    assert payout.number.startswith("RFN-")
    client.force_login(documents["cashier"])
    for path in (reverse("sales:refund-note-print", args=[payout.pk]), _share_path(payout)):
        html = client.get(path).content.decode()
        _company_details(html)
        assert payout.number in html


def test_uploaded_logo_is_shown_on_share_pages(client, documents, profile):
    profile.logo = SimpleUploadedFile("logo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    profile.save()
    html = client.get(_share_path(documents["invoice"])).content.decode()
    assert reverse("core:company-logo") in html
    assert client.get(reverse("core:company-logo")).status_code == 200  # no sign-in needed
