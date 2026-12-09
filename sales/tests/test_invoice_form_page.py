"""New invoice screen: one primary button, customer strip, labelled item cells."""

import pytest

pytestmark = pytest.mark.django_db


def test_new_invoice_has_one_primary_button_and_customer_strip(client, seller, customer):
    client.force_login(seller)
    html = client.get(f"/invoices/new/?customer={customer.pk}").content.decode()
    assert html.count("btn btn-primary") == 1
    assert "inv-head__customer" in html and customer.name in html
    assert "Number given when issued" in html and "inv-strip" not in html


def test_item_cells_carry_labels_for_the_stacked_layout(client, seller, customer):
    client.force_login(seller)
    html = client.get(f"/invoices/new/?customer={customer.pk}").content.decode()
    for label in ('data-label="Qty"', 'data-label="Unit price"', 'data-label="Amount"'):
        assert label in html
