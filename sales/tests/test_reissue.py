"""T100: reissue."""

from decimal import Decimal as D

import pytest

from core.exceptions import DomainError
from sales.services import record_payment, reissue_line
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db


def test_us4_6(seller, customer, abc, cash):
    inv = make_invoice(customer, seller, [ticket_line(abc), visa_line()])
    record_payment(
        customer,
        {"amount": "83000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "83000"}],
        seller,
    )
    ticket = inv.lines.get(service_type="AIR_TICKET")
    r = reissue_line(
        ticket,
        {
            "vendor_cost": "5000",
            "customer_charge": "6500",
            "reason": "New date",
            "new_details": {"route": "DAC-JED-DAC", "pnr": "NEW999"},
            "new_travel_date": "2027-03-10",
        },
        seller,
    )
    t = inv.totals
    assert (t.total, t.balance_due, t.status) == (D("89500"), D("6500"), "PARTIALLY_PAID")
    ticket.refresh_from_db()
    assert ticket.amounts.current_vendor_cost == D("77000") and ticket.amounts.profit == D("9500")
    assert (
        r.old_details["pnr"] == "ABC123"
        and r.new_details["pnr"] == "NEW999"
        and ticket.pnr == "NEW999"
    )
    reissue_line(
        ticket, {"vendor_cost": "0", "customer_charge": "500", "reason": "Name fix"}, seller
    )
    assert inv.totals.total == D("90000")


def test_direct_service_has_no_vendor_cost(seller, customer):
    inv = make_invoice(customer, seller, [visa_line()])
    with pytest.raises(DomainError):
        reissue_line(
            inv.lines.get(), {"vendor_cost": "100", "customer_charge": "100", "reason": "x"}, seller
        )


def test_reissue_adds_instalment(seller, customer, abc):
    import datetime as dt

    inv = make_invoice(
        customer,
        seller,
        [visa_line("1000")],
        instalments=[{"due_date": dt.date.today(), "amount": "1000"}],
    )
    reissue_line(
        inv.lines.get(), {"vendor_cost": "0", "customer_charge": "200", "reason": "Change"}, seller
    )
    assert inv.instalments.count() == 2
