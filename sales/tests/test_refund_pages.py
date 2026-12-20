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


def test_refund_figures_estimate_while_requested(queue):
    from sales.services import refund_figures

    requested = queue["requested"]
    figures = refund_figures(requested)
    assert figures["estimate"] is True
    assert figures["paid_for_line"] == Decimal("80000.00")
    assert figures["customer_refund"] == Decimal("70000.00")
    approved = refund_figures(queue["approved"])
    assert approved["estimate"] is False
    assert approved["customer_refund"] == queue["approved"].customer_refund_amount


def test_refund_figures_fall_back_to_the_snapshot(queue, approver):
    from sales.services import refund_figures, reject_refund

    requested = queue["requested"]
    # A charge the line can no longer carry: no estimate, only what was stored.
    LineRefund.objects.filter(pk=requested.pk).update(refund_charge=Decimal("999999"))
    requested.refresh_from_db()
    assert refund_figures(requested) == {
        "paid_for_line": Decimal("0.00"),
        "customer_refund": Decimal("0.00"),
        "estimate": False,
    }
    rejected = reject_refund(queue["requested"], "", approver)
    assert refund_figures(rejected)["estimate"] is False


def test_list_has_figure_cards_and_shows_every_refund(client, approver, queue):
    client.force_login(approver)
    response = client.get("/refunds/")
    html = response.content.decode()
    assert response.context["summary"]["requested"] == 1
    assert 'data-kpi="requested"' in html and "Awaiting approval" in html
    assert 'data-kpi="settle"' in html and 'data-kpi="vendor"' in html
    assert response.context["status"] == "" and len(response.context["page_obj"]) == 2
    assert "btn btn-primary" not in html
    # Each row opens the refund page; approving from the menu comes back to the list.
    assert f'data-href="/refunds/{queue["requested"].pk}/"' in html
    assert f'action="/refunds/{queue["requested"].pk}/approve/"' in html
    assert 'name="next" value="/refunds/"' in html


def test_figure_card_filters_its_queue_and_a_second_click_clears(client, approver, queue):
    client.force_login(approver)
    response = client.get("/refunds/?status=REQUESTED")
    assert [r.pk for r in response.context["page_obj"]] == [queue["requested"].pk]
    html = response.content.decode()
    assert 'data-kpi="requested" href="/refunds/" aria-current="true"' in html


def test_list_settle_and_vendor_queues(client, approver, queue):
    client.force_login(_grant(approver, "settle_vendor_refund"))
    rows = client.get("/refunds/?status=TO_SETTLE").context["page_obj"]
    assert [r.pk for r in rows] == [queue["approved"].pk]
    html = client.get("/refunds/?status=VENDOR_PENDING").content.decode()
    assert f"/vendors/refunds/{queue['approved'].pk}/settle/" in html
    assert f"/refunds/{queue['approved'].pk}/pay-out/" in html
    rejected = client.get("/refunds/?status=REJECTED").context["page_obj"]
    assert list(rejected) == []


def test_list_search_and_dates(client, approver, queue, seller, abc, cash):
    from customers.tests.factories import CustomerFactory

    other = CustomerFactory(name="Karim Uddin", owner=seller)
    _refund(seller, other, abc, cash)
    client.force_login(approver)
    rows = client.get("/refunds/?q=karim").context["page_obj"]
    assert [r.line.invoice.customer_id for r in rows] == [other.pk]
    number = queue["approved"].line.invoice.number
    assert [r.pk for r in client.get(f"/refunds/?q={number}").context["page_obj"]] == [
        queue["approved"].pk
    ]
    assert len(client.get("/refunds/?date_to=2020-01-01").context["page_obj"]) == 0
    response = client.get("/refunds/?date_from=2026-02-31&status=nonsense")
    assert response.status_code == 200 and len(response.context["page_obj"]) == 3


def test_list_empty_states(client, approver):
    client.force_login(approver)
    assert "No refunds yet." in client.get("/refunds/").content.decode()
    assert "No refunds match" in client.get("/refunds/?q=zzz").content.decode()


def test_detail_page_for_a_request(client, approver, queue):
    client.force_login(approver)
    refund = queue["requested"]
    response = client.get(f"/refunds/{refund.pk}/")
    html = response.content.decode()
    assert response.status_code == 200
    assert refund.line.invoice.number in html and "Cancelled trip" in html
    assert 'data-kpi="back"' in html and "Estimate until approved" in html
    assert "Refund requested" in html  # history
    assert f'action="/refunds/{refund.pk}/approve/"' in html
    assert f'action="/refunds/{refund.pk}/reject/"' in html
    assert html.count("btn btn-primary") == 1


def test_detail_page_after_approval_and_payout(client, approver, queue, cash):
    from sales.services import pay_out_customer_refund

    refund = queue["approved"]
    customer = refund.line.invoice.customer
    payout = pay_out_customer_refund(
        customer, "1000", {"method": "CASH", "paying_account": cash}, approver, refund
    )
    client.force_login(approver)
    html = client.get(f"/refunds/{refund.pk}/").content.decode()
    assert payout.number in html and f"/refund-notes/{payout.pk}/print/" in html
    assert "Refund approved" in html and "Paid out" in html
    assert "Estimate until approved" not in html
    assert f'action="/refunds/{refund.pk}/approve/"' not in html


def test_detail_page_is_404_out_of_scope(client, make_user, queue):
    from core.constants import DataLevel, Module

    outsider = make_user(perms=["sales.view_linerefund"], levels={Module.SALES: DataLevel.OWN})
    client.force_login(outsider)
    assert client.get(f"/refunds/{queue['requested'].pk}/").status_code == 404
    nobody = make_user(perms=[])
    client.force_login(nobody)
    assert client.get(f"/refunds/{queue['requested'].pk}/").status_code == 404


def test_approve_and_reject_return_to_next(client, approver, queue, seller, abc, cash):
    client.force_login(approver)
    refund = queue["requested"]
    detail = f"/refunds/{refund.pk}/"
    response = client.post(f"/refunds/{refund.pk}/approve/", {"next": detail})
    assert response["Location"] == detail
    second = _refund(seller, refund.line.invoice.customer, abc, cash)
    response = client.post(
        f"/refunds/{second.pk}/reject/", {"reason": "Not eligible", "next": "https://evil.test/"}
    )
    assert response["Location"] == "/refunds/"
    second.refresh_from_db()
    assert second.status == "REJECTED" and second.rejected_reason == "Not eligible"
    html = client.get(f"/refunds/{second.pk}/").content.decode()
    assert "Refund rejected" in html and "Not eligible" in html


def test_keep_as_credit_returns_to_the_refund(client, approver, queue):
    client.force_login(_grant(approver, "add_customerrefundpayout"))
    refund = queue["approved"]
    response = client.post(f"/refunds/{refund.pk}/pay-out/", {"keep_as_credit": "1"})
    assert response["Location"] == f"/refunds/{refund.pk}/"
    refund.refresh_from_db()
    assert refund.customer_settlement == "KEPT_AS_CREDIT"
    assert "Kept as customer credit" in client.get(response["Location"]).content.decode()


def test_payout_form_shows_refund_and_method_buttons(client, approver, queue):
    client.force_login(_grant(approver, "add_customerrefundpayout"))
    refund = queue["approved"]
    html = client.get(f"/refunds/{refund.pk}/pay-out/").content.decode()
    assert refund.line.invoice.number in html and "Cancelled trip" in html
    assert 'type="radio" class="btn-check" name="method"' in html
    assert html.count("btn btn-primary") == 1 and "Keep as credit" in html
    assert "Paid to" in html and "Choose an account" in html
    assert f'href="/refunds/{refund.pk}/">Cancel</a>' in html


def test_credit_payout_cancel_returns_to_customer(client, seller, queue):
    client.force_login(seller)
    customer = queue["approved"].line.invoice.customer
    html = client.get(f"/customers/{customer.pk}/credit/pay-out/").content.decode()
    assert f'href="/customers/{customer.pk}/">Cancel</a>' in html
    assert "Keep as credit" not in html
