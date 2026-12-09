"""Refund pages: queue summary, tabs, row actions and the pay-out form."""

from decimal import Decimal

import pytest
from django.contrib.auth.models import Permission

from sales.models import LineRefund
from sales.querysets import refund_summary
from sales.services import approve_refund, record_payment, request_refund
from sales.tests.factories import make_invoice, ticket_line

pytestmark = pytest.mark.django_db


def _grant(user, *codenames):
    user.user_permissions.add(*Permission.objects.filter(codename__in=codenames))
    return user.__class__.objects.get(pk=user.pk)  # drop the cached permissions


def _refund(seller, customer, abc, cash, approver=None):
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
    if approver:
        approve_refund(refund, approver)
        refund.refresh_from_db()
    return refund


@pytest.fixture
def queue(seller, approver, customer, abc, cash):
    """One refund awaiting approval, one approved and still to settle with the customer."""
    return {
        "requested": _refund(seller, customer, abc, cash),
        "approved": _refund(seller, customer, abc, cash, approver),
    }


def test_refund_summary(queue):
    approved = queue["approved"]
    summary = refund_summary(LineRefund.objects.all())
    assert summary["requested"] == 1
    assert summary["to_settle"] == 1
    assert summary["to_settle_amount"] == approved.customer_refund_amount
    assert summary["vendor_pending"] == 1
    assert summary["vendor_pending_amount"] == Decimal("65000.00")


def test_refund_summary_empty(db):
    summary = refund_summary(LineRefund.objects.all())
    assert summary["requested"] == 0 and summary["to_settle_amount"] == Decimal("0")


def test_list_has_summary_tabs_and_no_primary_buttons(client, approver, queue):
    client.force_login(approver)
    response = client.get("/refunds/")
    html = response.content.decode()
    assert response.context["summary"]["requested"] == 1
    assert 'aria-current="page"' in html and "Awaiting approval" in html
    assert "btn btn-sm btn-primary" not in html
    assert "Approve" in html and "mf-menu__item--danger" in html
    assert len(response.context["page_obj"]) == 1


def test_list_settle_and_vendor_tabs(client, approver, queue):
    client.force_login(_grant(approver, "settle_vendor_refund"))
    rows = client.get("/refunds/?status=TO_SETTLE").context["page_obj"]
    assert [r.pk for r in rows] == [queue["approved"].pk]
    html = client.get("/refunds/?status=VENDOR_PENDING").content.decode()
    assert f"/vendors/refunds/{queue['approved'].pk}/settle/" in html


def test_list_empty_state(client, approver):
    client.force_login(approver)
    assert "No refunds are waiting for approval." in client.get("/refunds/").content.decode()


def test_payout_form_shows_refund_and_method_buttons(client, approver, queue):
    client.force_login(_grant(approver, "add_customerrefundpayout"))
    refund = queue["approved"]
    html = client.get(f"/refunds/{refund.pk}/pay-out/").content.decode()
    assert refund.line.invoice.number in html and "Cancelled trip" in html
    assert 'type="radio" class="btn-check" name="method"' in html
    assert html.count("btn btn-primary") == 1 and "Keep as credit" in html
