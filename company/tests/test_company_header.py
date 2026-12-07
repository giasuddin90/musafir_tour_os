"""Printed documents and share pages show the Musafir logo when no company logo is uploaded."""

from types import SimpleNamespace

from django.template.loader import render_to_string
from django.urls import reverse


def _company(logo: str = "") -> SimpleNamespace:
    return SimpleNamespace(
        logo=logo,
        name="Musafir Tours",
        address="Dhaka",
        phone="",
        email="",
        trade_licence_no="",
        iata_code="",
        atab_no="",
    )


def test_header_falls_back_to_brand_logo() -> None:
    html = render_to_string("includes/company_header.html", {"company": _company()})
    assert "logo/musafir-logo.png" in html
    assert "<strong>Musafir Tours</strong>" in html


def test_header_uses_uploaded_company_logo() -> None:
    html = render_to_string("includes/company_header.html", {"company": _company("logo.png")})
    assert reverse("core:company-logo") in html
    assert "logo/musafir-logo.png" not in html
