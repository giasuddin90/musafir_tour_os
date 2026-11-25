"""T143: sales_figures, drill-down rows and line_for_expense."""

import datetime as dt
from decimal import Decimal as D

import pytest

from core.exceptions import DomainError
from sales.services import line_for_expense, reissue_line, sales_figure_rows, sales_figures
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db


def test_rows_add_up(seller, customer, abc, time_machine):
    time_machine.move_to("2026-11-20 10:00 +06:00")
    inv = make_invoice(
        customer,
        seller,
        [ticket_line(abc), visa_line()],
        issue_date=dt.date(2026, 11, 3),
        due_date=dt.date(2026, 11, 3),
    )
    reissue_line(
        inv.lines.get(service_type="AIR_TICKET"),
        {"vendor_cost": "5000", "customer_charge": "6500", "reason": "x"},
        seller,
    )
    start, end = dt.date(2026, 11, 1), dt.date(2026, 11, 30)
    figures = sales_figures(start, end)
    for st, total in figures.sales.items():
        assert sum(r.amount for r in sales_figure_rows("sales", st, start, end)) == total
    for st, total in figures.vendor_costs.items():
        assert sum(r.amount for r in sales_figure_rows("vendor_costs", st, start, end)) == total
    assert figures.vendor_costs["AIR_TICKET"] == D("77000")


def test_line_for_expense(seller, customer, make_user):
    draft = make_invoice(customer, seller, [visa_line()], confirm=False)
    with pytest.raises(DomainError) as err:
        line_for_expense(draft.lines.get().pk, seller)
    assert err.value.code == "LINE_NOT_LINKABLE"
