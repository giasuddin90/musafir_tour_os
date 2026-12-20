"""Small Sales screens: pick customer, refund, reissue, cancel, vendor cost.

Each action page shows what it acts on (invoice, customer, service) and has one strong button.
"""

import pytest
from django.contrib.auth.models import Permission

from sales.tests.factories import make_invoice, ticket_line

pytestmark = pytest.mark.django_db


def _primary_count(html):
    return html.count("btn btn-primary") + html.count("btn btn-danger")


def test_pick_customer_rows_link_without_a_button_each(client, seller, customer):
    client.force_login(seller)
    html = client.get("/invoices/new/").content.decode()
    assert f'href="/invoices/new/?customer={customer.pk}"' in html
    assert "Bill to this customer" not in html
    assert _primary_count(html) <= 1


@pytest.mark.parametrize("suffix", ["refund/", "reissue/", "vendor-cost/"])
def test_line_action_pages_show_the_line_in_context(client, seller, customer, abc, suffix):
    seller.user_permissions.add(
        *Permission.objects.filter(
            codename__in=["reissue_line", "request_refund", "change_vendor_cost"]
        )
    )
    seller = seller.__class__.objects.get(pk=seller.pk)
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    line = inv.lines.get()
    client.force_login(seller)
    response = client.get(f"/invoices/{inv.pk}/lines/{line.pk}/{suffix}")
    assert response.status_code == 200
    html = response.content.decode()
    assert 'class="inv-ctx"' in html
    assert inv.number in html and customer.name in html and line.description in html
    assert _primary_count(html) == 1


def test_refund_invoice_and_cancel_pages_show_context(client, seller, customer, abc):
    seller.user_permissions.add(*Permission.objects.filter(codename__in=["request_refund"]))
    seller = seller.__class__.objects.get(pk=seller.pk)
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    client.force_login(seller)
    for url in (f"/invoices/{inv.pk}/refund/", f"/invoices/{inv.pk}/cancel/"):
        html = client.get(url).content.decode()
        assert 'class="inv-ctx"' in html and customer.name in html, url
        assert _primary_count(html) == 1, url


def test_header_and_context_links_are_full_height_tap_targets(client, seller, customer, abc):
    """The customer name and invoice number links are 44px tall on phones (control height)."""
    from pathlib import Path

    from django.conf import settings

    inv = make_invoice(customer, seller, [ticket_line(abc)])
    client.force_login(seller)
    html = client.get(f"/invoices/{inv.pk}/cancel/").content.decode()
    assert 'class="mf-id inv-ctx__link"' in html
    css = (Path(settings.BASE_DIR) / "static/css/pages/invoice.css").read_text()
    rule = css.split(".inv-head__customer,\n.inv-head__change,\n.inv-ctx__link {", 1)
    assert len(rule) == 2, "one shared tap-target rule for the three links"
    assert "min-height: var(--mf-control-height);" in rule[1].split("}", 1)[0]


def test_payment_rows_are_whole_row_links(client, seller, customer, cash):
    """A payment row on the invoice (and an invoice row on the payment) is one big tap target."""
    from sales.services import record_payment

    inv = make_invoice(customer, seller, [ticket_line(None, price="5000")])
    payment = record_payment(
        customer,
        {"amount": "5000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "5000"}],
        seller,
    )
    client.force_login(seller)
    for url in (f"/invoices/{inv.pk}/", f"/payments/{payment.pk}/"):
        html = client.get(url).content.decode()
        assert 'class="mf-id inv-pay__no stretched-link"' in html


def test_bill_to_picker_uses_filter_bar_and_panel(client, seller, customer):
    client.force_login(seller)
    html = client.get("/invoices/new/").content.decode()
    assert "ven-filterbar" in html and "ven-panel__head" in html
    assert "Recent customers" in html and "btn-soft-primary" not in html
    searched = client.get("/invoices/new/", {"q": customer.name[:4]}).content.decode()
    assert 'class="btn btn-soft-primary" href="/invoices/new/"' in searched
    assert f"?customer={customer.pk}" in searched


def test_cancel_page_uses_form_sections_and_action_bar(client, seller, customer, abc):
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    line = inv.lines.get()
    client.force_login(seller)
    html = client.get(f"/invoices/{inv.pk}/cancel/").content.decode()
    assert 'id="sec-reason"' in html and 'id="sec-charges"' in html
    assert f'name="charge_{line.pk}"' in html
    bar = html.split('class="ven-actions', 1)[1].split("</div>", 1)[0]
    assert f'href="/invoices/{inv.pk}/"' in bar and "Keep invoice" in bar
    assert "btn btn-danger" in bar
