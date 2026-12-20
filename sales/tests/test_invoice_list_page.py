"""Invoice list: figure cards that filter, the filter bar, directory rows and empty states."""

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


def test_list_shows_figure_cards(client, seller, book):
    client.force_login(seller)
    response = client.get("/invoices/")
    html = response.content.decode()
    assert response.context["summary"]["overdue_count"] == 1
    assert "Outstanding" in html and "Overdue" in html and "Drafts" in html
    assert 'class="ven-kpis ven-kpis--four"' in html
    assert response.context["status"] == ""


@pytest.mark.parametrize(
    "query, key",
    [
        ("status=outstanding", "outstanding"),
        ("status=overdue", "overdue"),
        ("status=DRAFT", "draft"),
    ],
)
def test_figure_card_filters_and_a_second_click_clears(client, seller, book, query, key):
    client.force_login(seller)
    response = client.get(f"/invoices/?{query}")
    html = response.content.decode()
    expected = {
        "outstanding": {book["overdue"].pk, book["later"].pk},
        "overdue": {book["overdue"].pk},
        "draft": {book["draft"].pk},
    }[key]
    assert {inv.pk for inv in response.context["page_obj"]} == expected
    # The card that is on is marked and links back to the whole list.
    assert f'data-kpi="{key}" href="/invoices/" aria-current="true"' in html


def test_old_overdue_link_still_filters(client, seller, book):
    """Dashboard and report links use ?overdue=1; the status select shows it as Overdue."""
    client.force_login(seller)
    response = client.get("/invoices/?overdue=1")
    assert {inv.pk for inv in response.context["page_obj"]} == {book["overdue"].pk}
    assert response.context["status"] == "overdue"


def test_filter_bar_has_status_service_and_dates(client, seller, book):
    client.force_login(seller)
    html = client.get("/invoices/").content.decode()
    for name in (
        'name="q"',
        'name="status"',
        'name="service"',
        'name="date_from"',
        'name="date_to"',
    ):
        assert name in html
    assert 'value="overdue"' in html and 'value="outstanding"' in html
    assert "Clear all" not in html


def test_rows_open_the_invoice_and_show_services(client, seller, customer, book):
    two = make_invoice(customer, seller, [visa_line("100"), visa_line("200")])
    client.force_login(seller)
    response = client.get("/invoices/")
    html = response.content.decode()
    assert f'data-href="/invoices/{two.pk}/"' in html
    assert "bi-passport" in html
    assert "2 services" in html
    assert "Showing 1–5 of 5 invoices" in html


def test_row_menu_offers_what_each_invoice_allows(client, seller, book):
    client.force_login(seller)
    html = client.get("/invoices/").content.decode()
    assert f'href="/invoices/{book["draft"].pk}/edit/"' in html
    assert (
        f'/payments/new/?customer={book["later"].customer_id}&amp;invoice={book["later"].pk}'
        in html
    )
    assert f'href="/invoices/{book["paid"].pk}/print/"' in html
    # A paid invoice has nothing left to collect.
    assert f'invoice={book["paid"].pk}"' not in html


def test_dates_filter_by_issue_date(client, seller, book):
    client.force_login(seller)
    old = (timezone.localdate() - dt.timedelta(days=30)).isoformat()
    response = client.get(f"/invoices/?date_to={old}")
    assert {inv.pk for inv in response.context["page_obj"]} == {book["overdue"].pk}
    assert "Clear all" in response.content.decode()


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
