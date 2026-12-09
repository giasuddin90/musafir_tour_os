"""Customer documents: readable status, separated contact details, print button, amount up front."""

import pytest

from sales.services import record_payment, request_refund, share_link
from sales.tests.factories import make_invoice, ticket_line

pytestmark = pytest.mark.django_db


def test_invoice_print_reads_like_a_document(client, seller, customer, abc):
    customer.email = "family@example.com"
    customer.save()
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    request_refund(
        [inv.lines.get()],
        {"reason": "Trip cancelled", "vendor_refund_amount": "0", "refund_charge": "0"},
        seller,
    )
    client.force_login(seller)
    html = client.get(f"/invoices/{inv.pk}/print/").content.decode()
    assert "Refund_Pending" not in html and "Refund pending" in html
    assert f"{customer.primary_phone} · family@example.com" in html
    assert 'data-module="print"' in html and 'class="doc-parties"' in html


def test_receipt_puts_the_amount_first_on_print_and_share(client, seller, customer, cash):
    inv = make_invoice(customer, seller, [ticket_line(None, price="5000")])
    payment = record_payment(
        customer,
        {"amount": "5000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "5000"}],
        seller,
    )
    client.force_login(seller)
    printed = client.get(f"/receipts/{payment.pk}/print/").content.decode()
    assert 'class="doc-amount"' in printed and "Amount received" in printed
    assert inv.number in printed and 'data-module="print"' in printed
    client.logout()
    shared = client.get(share_link(payment)).content.decode()
    assert 'class="doc-amount"' in shared and "Back" not in shared
