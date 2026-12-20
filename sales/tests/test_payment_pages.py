"""Payment pages: list summary and method tabs, receipt detail, record form."""

import datetime as dt
from decimal import Decimal

import pytest
from django.utils import timezone

from sales.amounts import unapplied_amount
from sales.models import Payment
from sales.querysets import payment_summary
from sales.services import record_payment
from sales.tests.factories import make_invoice, visa_line

pytestmark = pytest.mark.django_db


def _pay(customer, user, account, amount, invoice=None, method="CASH", on=None, applied=None):
    reference = "" if method in ("CASH", "CUSTOMER_CREDIT") else f"TRX-{amount}"
    payment = record_payment(
        customer,
        {"amount": amount, "method": method, "receiving_account": account, "reference": reference},
        [{"invoice": invoice, "amount": applied or amount}] if invoice else [],
        user,
    )
    if on:
        Payment.objects.filter(pk=payment.pk).update(received_on=on)
        payment.refresh_from_db()
    return payment


@pytest.fixture
def ledger(seller, customer, cash):
    """Today 1,000 cash; 10 days ago 500 cash (this month only when today is past the 10th)."""
    today = timezone.localdate()
    inv = make_invoice(customer, seller, [visa_line("5000")])
    first = _pay(customer, seller, cash, "1000", inv)
    second = _pay(customer, seller, cash, "500", inv, on=today - dt.timedelta(days=10))
    return {"invoice": inv, "today": first, "older": second}


def test_payment_summary(ledger):
    today = timezone.localdate()
    summary = payment_summary(Payment.objects.all(), today)
    assert summary["today"] == Decimal("1000.00") and summary["today_count"] == 1
    assert summary["week"] == Decimal("1000.00") and summary["week_count"] == 1
    in_month = today.day > 10
    assert summary["month"] == Decimal("1500.00" if in_month else "1000.00")
    assert summary["month_count"] == (2 if in_month else 1)


def test_payment_summary_ignores_customer_credit(seller, customer, cash):
    inv = make_invoice(customer, seller, [visa_line("300")])
    _pay(customer, seller, cash, "800")  # 800 unapplied → customer credit
    _pay(customer, seller, None, "300", inv, method="CUSTOMER_CREDIT")
    summary = payment_summary(Payment.objects.all(), timezone.localdate())
    assert summary["today"] == Decimal("800.00") and summary["today_count"] == 1


def test_unapplied_amount(ledger, seller, customer, cash):
    assert unapplied_amount(ledger["today"]) == Decimal("0.00")
    partly = _pay(customer, seller, cash, "4000", ledger["invoice"], applied="3500")
    assert unapplied_amount(partly) == Decimal("500.00")


def test_list_has_figure_cards_and_method_filter(client, seller, ledger, customer, bkash):
    _pay(customer, seller, bkash, "200", method="BKASH")
    client.force_login(seller)
    response = client.get("/payments/")
    html = response.content.decode()
    assert response.context["summary"]["today_count"] == 2
    assert "Received today" in html and 'data-kpi="week"' in html
    assert response.context["range_on"] == ""
    rows = list(client.get("/payments/?method=BKASH").context["page_obj"])
    assert [p.method for p in rows] == ["BKASH"]


def test_figure_card_filters_its_days_and_a_second_click_clears(client, seller, ledger):
    client.force_login(seller)
    today = timezone.localdate().isoformat()
    response = client.get(f"/payments/?date_from={today}&date_to={today}")
    assert response.context["range_on"] == "today"
    assert [p.pk for p in response.context["page_obj"]] == [ledger["today"].pk]
    html = response.content.decode()
    # The card that is on links back to every payment.
    assert 'data-kpi="today" href="/payments/" aria-current="true"' in html


def test_week_and_month_cards_know_when_they_are_on(client, seller, ledger):
    client.force_login(seller)
    today = timezone.localdate()
    week = (today - dt.timedelta(days=6)).isoformat()
    on = client.get(f"/payments/?date_from={week}&date_to={today.isoformat()}")
    assert on.context["range_on"] == "week"
    other = client.get(f"/payments/?date_from=2020-01-01&date_to={today.isoformat()}")
    assert other.context["range_on"] == ""
    past = client.get("/payments/?date_from=2020-01-01&date_to=2020-01-31")
    assert past.context["range_on"] == "" and not list(past.context["page_obj"])


def test_list_filters_by_account_and_ignores_bad_dates(client, seller, ledger, customer, bkash):
    _pay(customer, seller, bkash, "200", method="BKASH")
    client.force_login(seller)
    rows = list(client.get(f"/payments/?account={bkash.pk}").context["page_obj"])
    assert [p.receiving_account_id for p in rows] == [bkash.pk]
    response = client.get("/payments/?date_from=2026-02-31&account=x")
    assert response.status_code == 200 and len(response.context["page_obj"]) == 3


def test_list_rows_say_where_the_money_went(client, seller, ledger, customer, cash):
    _pay(customer, seller, cash, "4000", ledger["invoice"], applied="3500")
    client.force_login(seller)
    response = client.get("/payments/")
    html = response.content.decode()
    first = response.context["rows"][0]
    assert first["unapplied"] == Decimal("500.00") and first["icon"] == "cash-stack"
    assert "৳500.00 kept as credit" in html
    assert f"To {ledger['invoice'].number}" in html
    assert f'data-href="/payments/{first["payment"].pk}/"' in html


def test_list_offers_clear_all_once_filtered(client, seller):
    client.force_login(seller)
    # The same tinted "Clear all" button as the vendor pages and the report filters.
    clear = (
        '<a class="btn btn-soft-primary" href="/payments/">'
        '<i class="bi bi-x-lg" aria-hidden="true"></i> Clear all</a>'
    )
    assert clear not in client.get("/payments/").content.decode()
    assert clear in client.get("/payments/?q=zzz").content.decode()
    assert clear in client.get("/payments/?date_to=2026-01-01").content.decode()


def test_list_empty_states(client, seller):
    client.force_login(seller)
    assert "No payments recorded yet." in client.get("/payments/").content.decode()
    html = client.get("/payments/?q=zzz").content.decode()
    assert "No payments match" in html


def test_receipt_detail_shows_credit_and_send_card(client, seller, customer, cash, ledger):
    partly = _pay(customer, seller, cash, "4000", ledger["invoice"], applied="3500")
    client.force_login(seller)
    html = client.get(f"/payments/{partly.pk}/").content.decode()
    assert "Kept as customer credit" in html and "৳500.00" in html
    assert 'name="sms"' in html and "Send to customer" in html
    assert "btn btn-primary" not in html
    assert 'data-kpi="credit"' in html and "Payment recorded" in html


def test_receipt_detail_for_credit_payment(client, seller, customer, cash):
    inv = make_invoice(customer, seller, [visa_line("300")])
    _pay(customer, seller, cash, "800")
    from_credit = _pay(customer, seller, None, "300", inv, method="CUSTOMER_CREDIT")
    client.force_login(seller)
    html = client.get(f"/payments/{from_credit.pk}/").content.decode()
    assert "Paid from credit" in html and "Credit already held" in html


def test_payment_history_names_link_sent(seller, customer, cash, ledger):
    from sales.services import share_document
    from sales.views_payments import payment_history

    payment = ledger["today"]
    assert [e["title"] for e in payment_history(payment)] == ["Payment recorded"]
    share_document(payment, ["WHATSAPP"], seller)
    payment.refresh_from_db()
    titles = [e["title"] for e in payment_history(payment)]
    assert titles == ["Receipt link sent to the customer", "Payment recorded"]


def test_record_form_uses_method_buttons_and_shows_what_is_owed(client, seller, customer):
    inv = make_invoice(customer, seller, [visa_line("2500")])
    client.force_login(seller)
    response = client.get(f"/payments/new/?customer={customer.pk}&invoice={inv.pk}")
    html = response.content.decode()
    assert response.context["owed"] == Decimal("2500.00")
    assert html.count('type="radio" class="btn-check" name="method"') == 6
    assert 'name="confirm_duplicate"' not in html
    assert html.count("btn btn-primary") == 1
    # Cancel returns to the invoice it was opened from; the invoice's box is filled in.
    assert f'href="/invoices/{inv.pk}/">Cancel</a>' in html
    assert f'name="alloc_{inv.pk}" placeholder="0.00" value="2500.00"' in html
    plain = client.get(f"/payments/new/?customer={customer.pk}").content.decode()
    assert f'href="/customers/{customer.pk}/">Cancel</a>' in plain


def test_record_form_keeps_typed_amounts_after_an_error(client, seller, customer):
    inv = make_invoice(customer, seller, [visa_line("2500")])
    client.force_login(seller)
    response = client.post(
        "/payments/new/",
        {
            "customer": customer.pk,
            "invoice": inv.pk,
            "amount": "",
            "received_on": timezone.localdate().isoformat(),
            "method": "CASH",
            f"alloc_{inv.pk}": "1200",
        },
    )
    html = response.content.decode()
    assert response.status_code == 200 and not Payment.objects.exists()
    assert f'name="alloc_{inv.pk}" placeholder="0.00" value="1200"' in html
