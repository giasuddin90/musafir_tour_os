"""Settle vendor refund page: sections, mode and method buttons, where Cancel and Save go."""

import pytest

from sales.services import approve_refund, record_payment, request_refund
from sales.tests.factories import make_invoice, ticket_line

pytestmark = pytest.mark.django_db
MANAGER = ["vendors.view_vendor", "vendors.settle_vendor_refund", "sales.view_cost_price"]


@pytest.fixture
def refund(seller, approver, customer, abc, cash):
    """An approved refund with ৳65,000 still to come back from ABC."""
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    record_payment(
        customer,
        {"amount": "80000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "80000"}],
        seller,
    )
    [refund] = request_refund(
        [inv.lines.get()],
        {"reason": "Cancelled trip", "vendor_refund_amount": "65000", "refund_charge": "10000"},
        seller,
    )
    return approve_refund(refund, approver)


def test_page_has_sections_buttons_and_one_save(client, make_user, refund):
    client.force_login(make_user(perms=MANAGER))
    html = client.get(f"/vendors/refunds/{refund.pk}/settle/").content.decode()
    assert "From the vendor" in html and "Settlement" in html
    assert refund.line.invoice.number in html and "Cancelled trip" in html and "৳65,000.00" in html
    assert (
        'type="radio" class="btn-check" name="mode" id="vs-mode-RECEIVED" value="RECEIVED" checked'
        in html
    )
    assert 'type="radio" class="btn-check" name="method"' in html
    assert "Choose an account" in html
    assert html.count("btn btn-primary") == 1
    assert 'href="/vendors/dues/">Cancel</a>' in html


def test_cancel_and_save_return_to_next(client, make_user, refund, cash):
    client.force_login(make_user(perms=MANAGER))
    back = f"/refunds/{refund.pk}/"
    html = client.get(f"/vendors/refunds/{refund.pk}/settle/?next={back}").content.decode()
    assert f'href="{back}">Cancel</a>' in html and f'name="next" value="{back}"' in html
    response = client.post(
        f"/vendors/refunds/{refund.pk}/settle/",
        {
            "mode": "RECEIVED",
            "settled_on": "2026-11-24",
            "method": "CASH",
            "account": cash.pk,
            "reference": "TRX-1",
            "next": back,
        },
    )
    assert response["Location"] == back
    refund.refresh_from_db()
    assert refund.vendor_refund_status == "RECEIVED" and refund.vendor_refund_reference == "TRX-1"


def test_unsafe_next_falls_back_to_dues(client, make_user, refund):
    client.force_login(make_user(perms=MANAGER))
    html = client.get(
        f"/vendors/refunds/{refund.pk}/settle/?next=https://evil.test/"
    ).content.decode()
    assert 'href="/vendors/dues/">Cancel</a>' in html
    response = client.post(
        f"/vendors/refunds/{refund.pk}/settle/",
        {"mode": "ADJUSTED", "settled_on": "2026-11-24", "next": "//evil.test/"},
    )
    assert response["Location"] == "/vendors/dues/"


def test_form_error_keeps_the_page(client, make_user, refund):
    client.force_login(make_user(perms=MANAGER))
    response = client.post(f"/vendors/refunds/{refund.pk}/settle/", {"mode": "", "settled_on": ""})
    assert response.status_code == 200
    assert "vendors/refund_settle.html" in [t.name for t in response.templates]


def test_refund_pages_link_here_with_next(client, approver, refund):
    from django.contrib.auth.models import Permission

    approver.user_permissions.add(Permission.objects.get(codename="settle_vendor_refund"))
    client.force_login(approver)
    detail = client.get(f"/refunds/{refund.pk}/").content.decode()
    assert f"/vendors/refunds/{refund.pk}/settle/?next=/refunds/{refund.pk}/" in detail
    listing = client.get("/refunds/").content.decode()
    assert f"/vendors/refunds/{refund.pk}/settle/?next=/refunds/" in listing


def test_page_is_404_without_permission_or_once_settled(client, make_user, refund):
    client.force_login(make_user(perms=["vendors.view_vendor"]))
    assert client.get(f"/vendors/refunds/{refund.pk}/settle/").status_code == 404
    client.force_login(make_user(perms=MANAGER))
    client.post(
        f"/vendors/refunds/{refund.pk}/settle/", {"mode": "ADJUSTED", "settled_on": "2026-11-24"}
    )
    assert client.get(f"/vendors/refunds/{refund.pk}/settle/").status_code == 404
