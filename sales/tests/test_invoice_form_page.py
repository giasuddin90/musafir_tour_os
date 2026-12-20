"""New invoice screen: one primary button, customer strip, labelled item cells."""

import pytest

pytestmark = pytest.mark.django_db


def test_new_invoice_has_one_primary_button_and_customer_strip(client, seller, customer):
    client.force_login(seller)
    html = client.get(f"/invoices/new/?customer={customer.pk}").content.decode()
    assert html.count("btn btn-primary") == 1
    assert "inv-head__customer" in html and customer.name in html
    assert "Number given when issued" in html and "inv-strip" not in html


def test_item_fields_have_visible_labels_and_a_details_toggle(client, seller, customer):
    client.force_login(seller)
    html = client.get(f"/invoices/new/?customer={customer.pk}").content.decode()
    for label in ("Saved service", "Qty", "Unit price (৳)", "Discount (৳)", "Booking details"):
        assert label in html
    assert "<table" not in html.split("data-lines", 1)[1].split("</section>", 1)[0]
    item = html.split("data-line>", 1)[1]
    assert item.index('name="lines-0-vendor"') < item.index("Booking details")


def test_bill_to_card_shows_what_the_customer_already_owes(client, seller, customer):
    from sales.tests.factories import make_invoice, ticket_line

    make_invoice(customer, seller, [ticket_line(None, price="5000")])
    client.force_login(seller)
    html = client.get(f"/invoices/new/?customer={customer.pk}").content.decode()
    assert 'id="sec-bill"' in html and "Already owes" in html and "৳5,000.00" in html


def test_new_invoice_ends_with_cancel_save_and_issue(client, seller, customer):
    client.force_login(seller)
    html = client.get(f"/invoices/new/?customer={customer.pk}").content.decode()
    actions = html.split('class="ven-actions', 1)[1]
    assert 'href="/invoices/"' in actions.split("</div>", 1)[0]
    assert 'value="draft"' in actions and 'value="send"' in actions
    assert html.count("btn btn-primary") == 1


def test_form_sections_and_clear_empty_choices(client, seller, customer):
    client.force_login(seller)
    html = client.get(f"/invoices/new/?customer={customer.pk}").content.decode()
    for heading in ('id="sec-bill"', 'id="items-h"', 'id="sec-instalments"', 'id="sec-notes"'):
        assert heading in html
    assert "Pick a saved service" in html
    assert "No vendor: direct service" in html
    assert "Choose an account" in html
    assert "---------" not in html


def test_edit_draft_cancels_to_the_invoice_and_offers_delete(client, seller, customer):
    from sales.tests.factories import make_invoice, visa_line

    inv = make_invoice(customer, seller, [visa_line()], confirm=False)
    client.force_login(seller)
    html = client.get(f"/invoices/{inv.pk}/edit/").content.decode()
    actions = html.split('class="ven-actions', 1)[1].split("</div>", 1)[0]
    assert f'href="/invoices/{inv.pk}/"' in actions
    assert 'id="sec-delete"' in html
    assert f'action="/invoices/{inv.pk}/delete/"' in html and "Yes, delete it" in html


def test_edit_draft_hides_delete_without_permission(client, make_user, customer, seller):
    from core.constants import DataLevel, Module
    from sales.tests.factories import make_invoice, visa_line

    editor = make_user(
        perms=["sales.view_invoice", "sales.add_invoice", "sales.change_invoice"],
        levels={Module.SALES: DataLevel.COMPANY, Module.CUSTOMERS: DataLevel.COMPANY},
    )
    inv = make_invoice(customer, seller, [visa_line()], confirm=False)
    client.force_login(editor)
    html = client.get(f"/invoices/{inv.pk}/edit/").content.decode()
    assert 'id="sec-delete"' not in html


def test_draft_page_sends_delete_to_the_edit_page(client, seller, customer):
    from sales.tests.factories import make_invoice, visa_line

    inv = make_invoice(customer, seller, [visa_line()], confirm=False)
    client.force_login(seller)
    html = client.get(f"/invoices/{inv.pk}/").content.decode()
    assert f'href="/invoices/{inv.pk}/edit/#sec-delete"' in html
    assert f'action="/invoices/{inv.pk}/delete/"' not in html
