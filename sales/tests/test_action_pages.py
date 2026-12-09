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
