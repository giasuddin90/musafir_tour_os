"""Invoice list: summary strip, quick status tabs, filter chips and empty states."""

import datetime as dt
from decimal import Decimal

import pytest
from django.utils import timezone

from sales.models import Invoice
from sales.querysets import invoice_summary
from sales.services import record_payment
from sales.tests.factories import make_invoice, visa_line

pytestmark = pytest.mark.django_db


@pytest.fixture
def book(seller, customer, cash):
    """Four invoices: overdue, due later, paid, draft."""
    today = timezone.localdate()
    overdue = make_invoice(
        customer,
        seller,
        [visa_line("1000")],
        issue_date=today - dt.timedelta(days=40),
        due_date=today - dt.timedelta(days=10),
    )
    later = make_invoice(
        customer,
        seller,
        [visa_line("2000")],
        issue_date=today,
        due_date=today + dt.timedelta(days=10),
    )
    paid = make_invoice(customer, seller, [visa_line("500")], issue_date=today, due_date=today)
    record_payment(
        customer,
        {"amount": "500", "method": "CASH", "receiving_account": cash},
        [{"invoice": paid, "amount": "500"}],
        seller,
    )
    draft = make_invoice(customer, seller, [visa_line("700")], confirm=False)
    return {"overdue": overdue, "later": later, "paid": paid, "draft": draft}


def test_summary_figures(book):
    summary = invoice_summary(Invoice.objects.with_totals(), timezone.localdate())
    assert summary["outstanding"] == Decimal("3000.00")
    assert summary["outstanding_count"] == 2
    assert summary["overdue"] == Decimal("1000.00")
    assert summary["overdue_count"] == 1
    assert summary["month_total"] == Decimal("2500.00")
    assert summary["month_count"] == 2
    assert summary["drafts"] == 1


def test_summary_of_nothing_is_zero(db):
    summary = invoice_summary(Invoice.objects.with_totals(), timezone.localdate())
    assert summary["outstanding"] == Decimal("0") and summary["drafts"] == 0


def test_list_shows_summary_and_tabs(client, seller, book):
    client.force_login(seller)
    response = client.get("/invoices/")
    html = response.content.decode()
    assert response.context["summary"]["overdue_count"] == 1
    assert "Outstanding" in html and "Overdue" in html and "Drafts" in html
    assert 'aria-current="page"' in html  # the "All" tab


def test_outstanding_filter(client, seller, book):
    client.force_login(seller)
    rows = list(client.get("/invoices/?outstanding=1").context["page_obj"])
    assert {inv.pk for inv in rows} == {book["overdue"].pk, book["later"].pk}


def test_active_filters_become_chips_with_clear_all(client, seller, book):
    client.force_login(seller)
    response = client.get("/invoices/?service=VISA&overdue=1")
    html = response.content.decode()
    labels = [label for label, _ in response.context["active_filters"]]
    assert "Visa" in labels and "Overdue" in labels
    assert "Clear all" in html


def test_filtered_empty_state_offers_to_clear(client, seller, book):
    client.force_login(seller)
    html = client.get("/invoices/?q=no-such-invoice").content.decode()
    assert "No invoices match these filters." in html and "Clear all" in html


def test_empty_book_invites_first_invoice(client, seller):
    client.force_login(seller)
    html = client.get("/invoices/").content.decode()
    assert "No invoices yet." in html
