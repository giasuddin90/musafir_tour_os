"""Invoice detail page: summary figures, one primary action, readable line details."""

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sales.amounts import paid_percent, profit_margin
from sales.line_details import detail_rows
from sales.services import record_payment
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db


def _totals(total, settled="0", vat="0", profit="0"):
    return SimpleNamespace(
        total=Decimal(total),
        amount_settled=Decimal(settled),
        vat_amount=Decimal(vat),
        profit=Decimal(profit),
    )


@pytest.mark.parametrize(
    "total, settled, expected",
    [
        ("0", "0", 0),
        ("1000", "0", 0),
        ("1000", "333", 33),
        ("1000", "1000", 100),
        ("100", "150", 100),
    ],
)
def test_paid_percent(total, settled, expected):
    assert paid_percent(_totals(total, settled)) == expected


def test_profit_margin_uses_revenue_without_vat():
    assert profit_margin(_totals("1150", vat="150", profit="200")) == Decimal("20.0")


def test_profit_margin_is_none_without_revenue():
    assert profit_margin(_totals("0")) is None


def test_detail_rows_show_dates_in_house_format():
    line = SimpleNamespace(
        pnr="",
        ticket_no="",
        service_type="TOUR",
        details={"package": "Bangkok", "start_date": "2026-01-25", "end_date": "not a date"},
    )
    assert detail_rows(line) == [
        ("Package", "Bangkok"),
        ("Start date", "25 Jan 2026"),
        ("End date", "not a date"),
    ]


def _page(client, user, invoice):
    client.force_login(user)
    response = client.get(f"/invoices/{invoice.pk}/")
    assert response.status_code == 200
    return response


def test_unpaid_invoice_offers_record_payment_as_the_one_primary_action(
    client, seller, customer, abc
):
    inv = make_invoice(
        customer, seller, [ticket_line(abc), visa_line()], due_date=dt.date(2026, 12, 31)
    )
    response = _page(client, seller, inv)
    html = response.content.decode()
    assert response.context["paid_percent"] == 0
    assert response.context["margin"] == Decimal("13.3")  # ৳11,000 profit on ৳83,000
    assert html.count("btn btn-primary") == 1
    assert "Record payment" in html
    assert inv.issue_date.strftime("%d %b %Y") in html
    assert "Cancel invoice" in html and "mf-menu__item--danger" in html


def test_paid_invoice_has_no_primary_action(client, seller, customer, abc, cash):
    inv = make_invoice(customer, seller, [visa_line()])
    record_payment(
        customer,
        {"amount": "3000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "3000"}],
        seller,
    )
    response = _page(client, seller, inv)
    html = response.content.decode()
    assert response.context["paid_percent"] == 100
    assert "btn btn-primary" not in html and "Record payment" not in html
    assert "RCP-" in html


def test_draft_offers_confirm(client, seller, customer):
    inv = make_invoice(customer, seller, [visa_line()], confirm=False)
    html = _page(client, seller, inv).content.decode()
    assert html.count("btn btn-primary") == 1 and "Confirm invoice" in html
    assert "Delete draft" in html


def test_margin_hidden_without_cost_permission(client, make_user, customer, seller, abc):
    from core.constants import DataLevel, Module

    viewer = make_user(
        perms=["sales.view_invoice", "customers.view_customer"],
        levels={Module.SALES: DataLevel.COMPANY, Module.CUSTOMERS: DataLevel.COMPANY},
    )
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    response = _page(client, viewer, inv)
    html = response.content.decode()
    assert response.context["margin"] is None
    assert "Profit" not in html and "margin" not in html.lower()


def test_details_card_shows_customer_dates_notes_and_sales_person(client, seller, customer):
    inv = make_invoice(customer, seller, [visa_line()], notes="Pay by the 20th please")
    html = _page(client, seller, inv).content.decode()
    assert "Invoice details" in html
    assert "Pay by the 20th please" in html
    assert f'href="/customers/{customer.pk}/"' in html
    assert str(seller) in html
    assert "Confirmed" in html


def test_history_lists_creation_and_confirmation(client, seller, customer):
    inv = make_invoice(customer, seller, [visa_line()])
    response = _page(client, seller, inv)
    titles = [e["title"] for e in response.context["history"]]
    assert "Confirmed" in titles and "Draft created" in titles
    assert 'id="history-h"' in response.content.decode()


def test_draft_history_names_the_edited_fields(client, seller, customer):
    from sales.services import save_draft

    inv = make_invoice(customer, seller, [visa_line()], confirm=False)
    save_draft(
        {
            "customer": customer,
            "lines": [visa_line()],
            "issue_date": inv.issue_date,
            "due_date": inv.due_date,
            "notes": "New note",
        },
        seller,
        inv,
    )
    history = _page(client, seller, inv).context["history"]
    edited = [e for e in history if e["title"] == "Draft edited"]
    assert edited and "Notes" in edited[0]["text"]


def test_figure_cards_four_with_profit_three_without(client, make_user, seller, customer, abc):
    from core.constants import DataLevel, Module

    inv = make_invoice(customer, seller, [ticket_line(abc)])
    assert "ven-kpis ven-kpis--four" in _page(client, seller, inv).content.decode()
    viewer = make_user(perms=["sales.view_invoice"], levels={Module.SALES: DataLevel.COMPANY})
    html = _page(client, viewer, inv).content.decode()
    assert 'class="ven-kpis"' in html and "ven-kpis--four" not in html


def test_overdue_balance_card_is_red(client, seller, customer):
    inv = make_invoice(
        customer,
        seller,
        [visa_line()],
        issue_date=dt.date(2026, 1, 1),
        due_date=dt.date(2026, 1, 10),
    )
    html = _page(client, seller, inv).content.decode()
    assert 'ven-kpi ven-kpi--danger" data-kpi="balance"' in html
