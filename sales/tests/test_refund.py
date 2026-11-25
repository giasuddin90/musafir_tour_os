"""T101: refunds (research R15)."""

from decimal import Decimal as D

import pytest

from core.exceptions import DomainError
from core.models import Notification
from sales.services import (
    approve_refund,
    customer_credit,
    pay_out_customer_refund,
    record_payment,
    refund_preview,
    reissue_line,
    request_refund,
)
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db


def paid_ticket(customer, seller, abc, cash, paid="80000"):
    inv = make_invoice(customer, seller, [ticket_line(abc)])
    record_payment(
        customer,
        {"amount": paid, "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": paid}],
        seller,
    )
    return inv, inv.lines.get()


def test_us4_7(seller, approver, customer, abc, cash):
    inv, line = paid_ticket(customer, seller, abc, cash)
    preview = refund_preview(line, "65000", "10000")
    assert preview["customer_refund"] == D("70000") and preview["line_profit_after"] == D("3000")
    [refund] = request_refund(
        [line],
        {"reason": "Trip cancelled", "vendor_refund_amount": "65000", "refund_charge": "10000"},
        seller,
    )
    assert Notification.objects.filter(user=approver, kind="REFUND_AWAITING_APPROVAL").exists()
    approve_refund(refund, approver)
    refund.refresh_from_db()
    assert refund.customer_refund_amount == D("70000") and refund.vendor_refund_status == "PENDING"
    assert line.amounts.status == "REFUNDED" and line.amounts.profit == D("3000")
    assert inv.totals.status == "REFUNDED"
    assert customer_credit(customer) == D("70000")
    payout = pay_out_customer_refund(
        customer, "70000", {"method": "CASH", "paying_account": cash}, approver, refund
    )
    assert payout.number.startswith("RFN-") and customer_credit(customer) == 0


def test_requester_cannot_approve(approver, customer, abc, cash):
    inv, line = paid_ticket(customer, approver, abc, cash)
    [refund] = request_refund(
        [line], {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "0"}, approver
    )
    with pytest.raises(DomainError) as err:
        approve_refund(refund, approver)
    assert err.value.code == "SELF_APPROVAL"


def test_refund_before_full_payment(seller, approver, customer, abc, cash):
    inv, line = paid_ticket(customer, seller, abc, cash, paid="5000")
    [refund] = request_refund(
        [line], {"reason": "x", "vendor_refund_amount": "65000", "refund_charge": "10000"}, seller
    )
    approve_refund(refund, approver)
    refund.refresh_from_db()
    assert refund.customer_refund_amount == 0
    assert inv.totals.balance_due == D("5000") and inv.totals.status == "PARTIALLY_PAID"


def test_direct_service_refund(seller, approver, customer, cash):
    inv = make_invoice(customer, seller, [visa_line()])
    record_payment(
        customer,
        {"amount": "3000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "3000"}],
        seller,
    )
    with pytest.raises(DomainError):
        request_refund(
            [inv.lines.get()],
            {"reason": "x", "vendor_refund_amount": "1", "refund_charge": "0"},
            seller,
        )
    [refund] = request_refund(
        [inv.lines.get()],
        {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "500"},
        seller,
    )
    approve_refund(refund, approver)
    refund.refresh_from_db()
    assert refund.vendor_refund_status == "NOT_APPLICABLE" and refund.customer_refund_amount == D(
        "2500"
    )


def test_limits_and_open_refund(seller, customer, abc, cash):
    inv, line = paid_ticket(customer, seller, abc, cash)
    with pytest.raises(DomainError) as err:
        request_refund(
            [line], {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "90000"}, seller
        )
    assert err.value.code == "REFUND_CHARGE_TOO_HIGH"
    with pytest.raises(DomainError) as err:
        request_refund(
            [line], {"reason": "x", "vendor_refund_amount": "80000", "refund_charge": "0"}, seller
        )
    assert err.value.code == "VENDOR_REFUND_TOO_HIGH"
    request_refund(
        [line], {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "0"}, seller
    )
    with pytest.raises(DomainError) as err:
        request_refund(
            [line], {"reason": "x", "vendor_refund_amount": "0", "refund_charge": "0"}, seller
        )
    assert err.value.code == "REFUND_ALREADY_OPEN"


def test_reissues_then_refund_uses_latest_total(seller, approver, customer, abc, cash):
    inv, line = paid_ticket(customer, seller, abc, cash)
    reissue_line(line, {"vendor_cost": "5000", "customer_charge": "6500", "reason": "date"}, seller)
    preview = refund_preview(line, "70000", "10000")
    assert preview["line_current_total"] == D("86500") and preview["revenue_reversed"] == D("76500")


def test_whole_invoice_refund(seller, approver, customer, abc, cash):
    inv = make_invoice(customer, seller, [ticket_line(abc), visa_line()])
    lines = list(inv.lines.all())
    refunds = request_refund(
        lines,
        {
            "reason": "All cancelled",
            "amounts": {
                lines[0].pk: {"vendor_refund_amount": "65000", "refund_charge": "10000"},
                lines[1].pk: {"vendor_refund_amount": "0", "refund_charge": "0"},
            },
        },
        seller,
    )
    assert len(refunds) == 2
