"""Printed documents and share pages carry the company and branch details (Feature Scope 001)."""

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
def ctg(other_branch):
    other_branch.name = "Chattogram (Agrabad)"
    other_branch.address = "Sample Tower, Agrabad, Chattogram"
    other_branch.phone = "+8801800000001"
    other_branch.email = "ctg@musafir.test"
    other_branch.save()
    return other_branch


@pytest.fixture
def documents(profile, branch, ctg, seller, customer, cash, make_user):
    """An invoice and receipt raised in Dhaka; a refund note paid out in Chattogram."""
    branch.name = "Dhaka (Gulshan)"
    branch.phone = "+8801700000001"
    branch.email = "dhaka@musafir.test"
    branch.save()
    invoice = make_invoice(customer, seller, [visa_line()])
    payment = record_payment(
        customer,
        {"amount": "5000", "method": "CASH", "receiving_account": cash},
        [{"invoice": invoice, "amount": "3000"}],
        seller,
    )
    from finance.tests.factories import MoneyAccountFactory

    ctg_cash = MoneyAccountFactory(name="Cash – Chattogram", kind="CASH", branch=ctg)
    ctg_cashier = make_user(perms=SELLER_PERMS, user_branch=ctg, name="CTG cashier")
    payout = pay_out_customer_refund(
        customer, D("2000"), {"method": "CASH", "paying_account": ctg_cash}, ctg_cashier
    )
    return {"invoice": invoice, "payment": payment, "payout": payout, "ctg_cashier": ctg_cashier}


def _share_path(document):
    return "/s/" + share_link(document).split("/s/", 1)[1]


def _company_details(html):
    for text in ("Musafir Tours", "https://musafir.test", LICENCE, IATA, ATAB):
        assert text in html, text
    assert "logo/musafir-logo.png" in html


def _branch_details(html, name, address, phone, email):
    for text in (name, address, phone, email):
        assert text in html, text


def test_invoice_print_and_share_page(client, documents, seller):
    invoice = documents["invoice"]
    client.force_login(seller)
    for path in (reverse("sales:invoice-print", args=[invoice.pk]), _share_path(invoice)):
        html = client.get(path).content.decode()
        _company_details(html)
        _branch_details(
            html,
            "Dhaka (Gulshan)",
            "House 1, Road 2, Dhaka",
            "+8801700000001",
            "dhaka@musafir.test",
        )
        assert invoice.number in html


def test_receipt_print_and_share_page(client, documents, seller):
    payment = documents["payment"]
    client.force_login(seller)
    for path in (reverse("sales:receipt-print", args=[payment.pk]), _share_path(payment)):
        html = client.get(path).content.decode()
        _company_details(html)
        _branch_details(
            html,
            "Dhaka (Gulshan)",
            "House 1, Road 2, Dhaka",
            "+8801700000001",
            "dhaka@musafir.test",
        )
        assert payment.number in html


def test_refund_note_shows_the_branch_that_numbered_it(client, documents):
    payout = documents["payout"]
    assert "-CTG-" in payout.number and payout.branch.code == "CTG"
    client.force_login(documents["ctg_cashier"])
    for path in (reverse("sales:refund-note-print", args=[payout.pk]), _share_path(payout)):
        html = client.get(path).content.decode()
        _company_details(html)
        _branch_details(
            html,
            "Chattogram (Agrabad)",
            "Sample Tower, Agrabad, Chattogram",
            "+8801800000001",
            "ctg@musafir.test",
        )
        assert "House 1, Road 2, Dhaka" not in html
        assert payout.number in html


def test_uploaded_logo_is_shown_on_share_pages(client, documents, profile):
    profile.logo = SimpleUploadedFile("logo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    profile.save()
    html = client.get(_share_path(documents["invoice"])).content.decode()
    assert reverse("core:company-logo") in html
    assert client.get(reverse("core:company-logo")).status_code == 200  # no sign-in needed


def test_branch_without_details_falls_back_to_head_office(client, documents, seller, branch):
    branch.address = branch.phone = branch.email = ""
    branch.save()
    html = client.get(_share_path(documents["invoice"])).content.decode()
    _branch_details(
        html, "Dhaka (Gulshan)", "Head office, Sample Road, Dhaka", "+8801700000000", "info@musafir"
    )
