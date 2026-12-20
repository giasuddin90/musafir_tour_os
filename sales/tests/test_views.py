"""T104: sales views and JSON contracts."""

import json

import pytest

from core.constants import DataLevel, Module
from sales.models import Invoice
from sales.tests.factories import ServiceItemFactory, make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db


def post_invoice(client, customer, action, extra=None, vendor=None, cost=True):
    data = {
        "customer": str(customer.pk),
        "action": action,
        "issue_date": "2026-11-24",
        "due_date": "2026-11-30",
        "lines-TOTAL_FORMS": "2",
        "lines-INITIAL_FORMS": "0",
        "lines-MIN_NUM_FORMS": "1",
        "lines-MAX_NUM_FORMS": "1000",
        "lines-0-service_type": "AIR_TICKET",
        "lines-0-description": "Air ticket",
        "lines-0-quantity": "1",
        "lines-0-unit_price": "80000",
        "lines-0-discount": "0",
        "lines-0-vendor": str(vendor.pk) if vendor else "",
        "lines-0-airline": "Saudia",
        "lines-0-route": "DAC-JED",
        "lines-0-pnr": "abc123",
        "lines-1-service_type": "VISA",
        "lines-1-description": "Visa fee",
        "lines-1-quantity": "1",
        "lines-1-unit_price": "3000",
        "lines-1-discount": "0",
        "lines-1-country": "Saudi Arabia",
        "lines-1-visa_type": "Umrah",
        "send_whatsapp": "on",
    }
    if cost:
        data["lines-0-vendor_cost"] = "72000"
    data.update(extra or {})
    return client.post("/invoices/new/", data)


def test_single_screen_pay_flow(client, seller, customer, abc, cash):
    client.force_login(seller)
    assert client.get(f"/invoices/new/?customer={customer.pk}").status_code == 200
    response = post_invoice(
        client,
        customer,
        "pay",
        {"pay_amount": "83000", "pay_method": "CASH", "pay_account": cash.pk},
        vendor=abc,
    )
    assert response.status_code == 302
    inv = Invoice.objects.get()
    assert inv.totals.status == "PAID" and inv.lines.get(service_type="AIR_TICKET").pnr == "ABC123"
    detail = client.get(f"/invoices/{inv.pk}/").content.decode()
    assert "Profit" in detail and "৳8,000.00" in detail


def test_cost_hidden_without_permission(client, make_user, customer, abc):
    exec_ = make_user(
        perms=["sales.view_invoice", "sales.add_invoice", "customers.view_customer"],
        levels={Module.SALES: DataLevel.COMPANY, Module.CUSTOMERS: DataLevel.COMPANY},
    )
    client.force_login(exec_)
    page = client.get(f"/invoices/new/?customer={customer.pk}").content.decode()
    assert "vendor_cost" not in page
    post_invoice(client, customer, "send", vendor=abc, cost=False)
    inv = Invoice.objects.get()
    assert inv.lines.get(service_type="AIR_TICKET").vendor_cost is None
    detail = client.get(f"/invoices/{inv.pk}/").content.decode()
    assert "Profit" not in detail and "72,000" not in detail
    printed = client.get(f"/invoices/{inv.pk}/print/").content.decode()
    assert "ABC Consolidator" not in printed and "Profit" not in printed and "PNR" in printed


def test_draft_edit_and_confirm(client, seller, customer):
    client.force_login(seller)
    post_invoice(client, customer, "draft")
    inv = Invoice.objects.get()
    assert inv.state == "DRAFT" and client.get(f"/invoices/{inv.pk}/edit/").status_code == 200
    client.post(f"/invoices/{inv.pk}/confirm/")
    inv.refresh_from_db()
    assert inv.state == "CONFIRMED"
    assert client.get(f"/invoices/{inv.pk}/edit/").status_code == 404


def test_share_link_and_private_page(client, seller, customer, abc):
    from sales.services import share_link

    inv = make_invoice(customer, seller, [ticket_line(abc), visa_line()])
    url = share_link(inv)
    path = url.split("localhost:8000")[1] if "localhost:8000" in url else url
    response = client.get(path)
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    html = response.content.decode()
    assert "ABC Consolidator" not in html and "Saudi Arabia" in html
    assert client.get("/s/i/bad-token/").status_code == 404


def test_json_endpoints(client, seller, customer, abc, cash):
    ServiceItemFactory(
        name="Umrah package", service_type="HAJJ_UMRAH", default_price="185000", default_vendor=abc
    )
    client.force_login(seller)
    results = client.get("/api/services/search/?q=umrah").json()["results"]
    assert (
        results[0]["default_price"] == "185000.00"
        and results[0]["default_vendor"]["name"] == "ABC Consolidator"
    )
    assert (
        client.get("/api/vendors/search/?q=abc").json()["results"][0]["name"] == "ABC Consolidator"
    )
    priced = client.post(
        "/api/invoices/price/",
        json.dumps(
            {
                "customer_id": str(customer.pk),
                "lines": [
                    {
                        "service_type": "AIR_TICKET",
                        "quantity": 1,
                        "unit_price": "80000.00",
                        "discount": "0",
                        "vendor_cost": "72000.00",
                    },
                    {
                        "service_type": "VISA",
                        "quantity": 1,
                        "unit_price": "3000.00",
                        "discount": "0",
                    },
                ],
            }
        ),
        content_type="application/json",
    ).json()
    assert priced["total"] == "83000.00" and priced["lines"][0]["profit"] == "8000.00"
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    line = inv.lines.get()
    from sales.services import record_payment

    record_payment(
        customer,
        {"amount": "80000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "80000"}],
        seller,
    )
    r = client.post(
        f"/api/invoices/{inv.pk}/lines/{line.pk}/reissue-preview/",
        {"vendor_cost": "5000", "customer_charge": "6500"},
        content_type="application/json",
    ).json()
    assert r["invoice_total_after"] == "86500.00" and r["status_after"] == "PARTIALLY_PAID"
    f = client.post(
        f"/api/invoices/{inv.pk}/lines/{line.pk}/refund-preview/",
        {"vendor_refund_amount": "65000", "refund_charge": "10000"},
        content_type="application/json",
    ).json()
    assert f["customer_refund"] == "70000.00" and f["line_profit_after"] == "3000.00"
    bad = client.post(
        f"/api/invoices/{inv.pk}/lines/{line.pk}/refund-preview/",
        {"vendor_refund_amount": "0", "refund_charge": "99999"},
        content_type="application/json",
    )
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "REFUND_CHARGE_TOO_HIGH"
    assert (
        client.get("/api/payments/duplicate-check/?method=BKASH&reference=none").json()["duplicate"]
        is False
    )


def test_discount_over_limit_json(client, make_user, customer):
    exec_ = make_user(perms=["sales.add_invoice"], discount_limit="5")
    client.force_login(exec_)
    response = client.post(
        "/api/invoices/price/",
        json.dumps(
            {
                "lines": [
                    {"service_type": "VISA", "quantity": 1, "unit_price": "1000", "discount": "200"}
                ]
            }
        ),
        content_type="application/json",
    )
    assert response.status_code == 403 and response.json()["error"]["code"] == "DISCOUNT_OVER_LIMIT"


def test_removed_features_404(client, seller):
    client.force_login(seller)
    for path in ("/quotations/", "/pos/", "/inventory/"):
        assert client.get(path).status_code == 404


def test_refund_list_approve_payout_pages(client, seller, approver, customer, abc, cash):
    from sales.services import record_payment

    inv = make_invoice(customer, seller, [ticket_line(abc)])
    record_payment(
        customer,
        {"amount": "80000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "80000"}],
        seller,
    )
    client.force_login(seller)
    client.post(
        f"/invoices/{inv.pk}/lines/{inv.lines.get().pk}/refund/",
        {"vendor_refund_amount": "65000", "refund_charge": "10000", "reason": "cancelled"},
    )
    [refund] = list(inv.lines.get().refunds.all())
    assert (
        client.post(f"/refunds/{refund.pk}/approve/").status_code == 404
    )  # seller lacks approve_refund
    client.force_login(approver)
    assert client.get("/refunds/?status=REQUESTED").status_code == 200
    client.post(f"/refunds/{refund.pk}/approve/")
    refund.refresh_from_db()
    assert refund.status == "APPROVED"
    response = client.post(
        f"/refunds/{refund.pk}/pay-out/",
        {"amount": "70000", "paid_on": "2026-11-24", "method": "CASH", "paying_account": cash.pk},
    )
    assert response.status_code == 302 and client.get(response["Location"]).status_code == 200


def test_payment_page_and_duplicate_warning(client, seller, customer, bkash):
    inv = make_invoice(customer, seller, [visa_line("83000")])
    client.force_login(seller)
    assert client.get(f"/payments/new/?customer={customer.pk}&invoice={inv.pk}").status_code == 200
    data = {
        "customer": customer.pk,
        "amount": "20000",
        "received_on": "2026-11-24",
        "method": "BKASH",
        "receiving_account": bkash.pk,
        "reference": "8N7XYZ",
        f"alloc_{inv.pk}": "20000",
    }
    assert client.post("/payments/new/", data).status_code == 302
    second = client.post("/payments/new/", {**data, "amount": "1000", f"alloc_{inv.pk}": "1000"})
    assert second.status_code == 200 and b"Possible duplicate" in second.content
    assert client.get("/payments/").status_code == 200


def test_cancel_and_vendor_cost_pages(client, seller, customer, abc):
    inv = make_invoice(customer, seller, [ticket_line(abc, cost=None)])
    line = inv.lines.get()
    client.force_login(seller)
    assert client.get(f"/invoices/{inv.pk}/lines/{line.pk}/vendor-cost/").status_code == 200
    client.post(
        f"/invoices/{inv.pk}/lines/{line.pk}/vendor-cost/",
        {"vendor": abc.pk, "vendor_cost": "72000"},
    )
    line.refresh_from_db()
    assert line.vendor_cost == 72000
    client.post(f"/invoices/{inv.pk}/cancel/", {"reason": "changed", f"charge_{line.pk}": "1000"})
    inv.refresh_from_db()
    assert inv.state == "CANCELLED"


def test_out_of_scope_invoice_404(client, make_user, customer, seller):
    inv = make_invoice(customer, seller, [visa_line()])
    other = make_user(perms=["sales.view_invoice"], levels={Module.SALES: DataLevel.OWN})
    client.force_login(other)
    assert client.get(f"/invoices/{inv.pk}/").status_code == 404
    assert client.get("/invoices/").status_code == 200


def test_invoice_list_has_new_invoice_button(client, seller):
    client.force_login(seller)
    resp = client.get("/invoices/")
    assert b'href="/invoices/new/"' in resp.content


def test_invoice_screen_follows_prototype_layout(client, seller, customer):
    """Bill to, Items, Margin, Summary and payment-method buttons (prototype "New invoice")."""
    client.force_login(seller)
    page = client.get(f"/invoices/new/?customer={customer.pk}").content.decode()
    for heading in (
        "Bill to",
        "Items",
        "Margin on this invoice",
        "Summary",
        "Record a payment",
    ):
        assert heading in page
    assert 'type="radio" class="btn-check" name="pay_method"' in page
    assert 'value="CASH" checked' in page


def test_missing_visa_details_show_beside_the_fields(client, seller, customer):
    """No raw field names: each missing detail says what to enter, next to its box."""
    client.force_login(seller)
    response = post_invoice(
        client, customer, "draft", {"lines-1-country": "", "lines-1-visa_type": ""}
    )
    html = response.content.decode()
    assert response.status_code == 200 and not Invoice.objects.exists()
    assert "Enter the country." in html and "Enter the visa type." in html
    assert "visa_type:" not in html and "required for this service" not in html


def test_new_invoice_opens_the_form_with_a_customer_dropdown(client, seller, customer):
    """New invoice goes straight to the form; the customer is picked in a dropdown there."""
    client.force_login(seller)
    html = client.get("/invoices/new/").content.decode()
    assert 'data-module="invoice"' in html
    assert '<select name="customer"' in html and 'data-module="customer-select"' in html
    assert f'<option value="{customer.pk}"' in html
    assert "/api/customers/search/" in html


def test_customer_in_the_link_is_preselected(client, seller, customer):
    client.force_login(seller)
    html = client.get(f"/invoices/new/?customer={customer.pk}").content.decode()
    assert f'<option value="{customer.pk}" selected' in html
    assert "data-bill-facts" in html


def test_saving_without_a_customer_says_what_to_do(client, seller, customer):
    client.force_login(seller)
    resp = post_invoice(client, customer, "draft", {"customer": ""})
    assert resp.status_code == 200
    assert "Choose the customer this invoice is for." in resp.content.decode()
    assert not Invoice.objects.exists()


def test_customer_outside_your_scope_cannot_be_billed(client, make_user, customer):
    from sales.tests.conftest import SELLER_PERMS

    own = make_user(
        perms=SELLER_PERMS,
        levels={Module.SALES: DataLevel.OWN, Module.CUSTOMERS: DataLevel.OWN},
    )
    client.force_login(own)
    assert f'<option value="{customer.pk}"' not in client.get("/invoices/new/").content.decode()
    resp = post_invoice(client, customer, "draft")
    assert resp.status_code == 200 and not Invoice.objects.exists()


def test_lead_invoice_keeps_its_customer_fixed(client, seller, customer):
    from crm.models import Lead

    lead = Lead.objects.create(
        contact_name="Rahim", source_id="PHONE", service="VISA", owner=seller, customer=customer
    )
    client.force_login(seller)
    html = client.get(f"/invoices/new/?lead={lead.pk}").content.decode()
    assert '<select name="customer"' not in html
    assert f'<input type="hidden" name="customer" value="{customer.pk}">' in html
