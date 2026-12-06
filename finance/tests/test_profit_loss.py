"""T142: profit & loss — the Story 6 independent test and edge cases."""

import datetime as dt
from decimal import Decimal as D

import pytest

from company.tests.factories import BranchFactory
from finance.reports import company_net_profit, profit_and_loss, to_csv
from finance.services import record_expense
from sales.services import (
    approve_refund,
    cancel_invoice,
    record_payment,
    reissue_line,
    request_refund,
)
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db
NOV = (dt.date(2026, 11, 1), dt.date(2026, 11, 30))


@pytest.fixture
def story6(accountant, seller, customer, abc, cats, bank, cash, time_machine):
    time_machine.move_to("2026-11-20 10:00 +06:00")
    inv = make_invoice(
        customer,
        seller,
        [ticket_line(abc), visa_line()],
        issue_date=dt.date(2026, 11, 3),
        due_date=dt.date(2026, 11, 10),
    )
    reissue_line(
        inv.lines.get(service_type="AIR_TICKET"),
        {
            "vendor_cost": "5000",
            "customer_charge": "6500",
            "reason": "date",
            "reissued_on": dt.date(2026, 11, 15),
        },
        seller,
    )
    record_expense(
        {
            "spent_on": dt.date(2026, 11, 5),
            "category": cats["Office rent"],
            "amount": "6000",
            "paid_from": bank,
        },
        None,
        accountant,
    )
    record_expense(
        {
            "spent_on": dt.date(2026, 11, 6),
            "category": cats["Internet & phone"],
            "amount": "1500",
            "paid_from": cash,
        },
        None,
        accountant,
    )
    return inv


def test_independent_test(story6, accountant):
    pl = profit_and_loss(*NOV, accountant)
    c = pl.current
    assert (
        c.total_sales,
        c.total_vendor_costs,
        c.gross_profit,
        c.total_expenses,
        c.net_profit,
    ) == (D("89500"), D("77000"), D("12500"), D("7500"), D("5000"))
    assert c.sales == {"AIR_TICKET": D("86500"), "VISA": D("3000")}
    assert c.vat_note == 0 and not pl.is_loss


def test_company_net_profit_matches_the_pl(story6, accountant):
    """Investor shares use the same net profit the P&L shows."""
    assert (
        company_net_profit(*NOV)
        == profit_and_loss(*NOV, accountant).current.net_profit
        == D("5000")
    )


def test_refund_in_same_month(accountant, approver, seller, customer, abc, cash, time_machine):
    time_machine.move_to("2026-11-20 10:00 +06:00")
    inv = make_invoice(
        customer,
        seller,
        [ticket_line(abc)],
        issue_date=dt.date(2026, 11, 2),
        due_date=dt.date(2026, 11, 2),
    )
    record_payment(
        customer,
        {"amount": "80000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "80000"}],
        seller,
    )
    [refund] = request_refund(
        [inv.lines.get()],
        {"reason": "x", "vendor_refund_amount": "65000", "refund_charge": "10000"},
        seller,
    )
    approve_refund(refund, approver)
    c = profit_and_loss(*NOV, accountant).current
    assert (c.total_sales, c.total_vendor_costs, c.gross_profit) == (
        D("10000"),
        D("7000"),
        D("3000"),
    )


def test_part_paid_refund_reduces_sales_by_line_total_minus_charge(
    accountant, approver, seller, customer, abc, cash, time_machine
):
    time_machine.move_to("2026-11-20 10:00 +06:00")
    inv = make_invoice(
        customer,
        seller,
        [ticket_line(abc)],
        issue_date=dt.date(2026, 11, 2),
        due_date=dt.date(2026, 11, 2),
    )
    record_payment(
        customer,
        {"amount": "5000", "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": "5000"}],
        seller,
    )
    [refund] = request_refund(
        [inv.lines.get()],
        {"reason": "x", "vendor_refund_amount": "65000", "refund_charge": "10000"},
        seller,
    )
    approve_refund(refund, approver)
    assert profit_and_loss(*NOV, accountant).current.total_sales == D("10000")


def test_cancelled_counts_only_charge_and_later_month_changes(
    accountant, approver, seller, customer, abc, cash, time_machine
):
    time_machine.move_to("2026-11-20 10:00 +06:00")
    inv = make_invoice(
        customer,
        seller,
        [ticket_line(abc)],
        issue_date=dt.date(2026, 11, 2),
        due_date=dt.date(2026, 11, 2),
    )
    cancel_invoice(inv, "x", {inv.lines.get().pk: "1000"}, seller)
    c = profit_and_loss(*NOV, accountant).current
    assert (c.total_sales, c.total_vendor_costs) == (D("0"), D("1000"))
    other = make_invoice(
        customer,
        seller,
        [ticket_line(abc)],
        issue_date=dt.date(2026, 11, 5),
        due_date=dt.date(2026, 11, 5),
    )
    record_payment(
        customer,
        {"amount": "80000", "method": "CASH", "receiving_account": cash},
        [{"invoice": other, "amount": "80000"}],
        seller,
    )
    time_machine.move_to("2026-12-05 10:00 +06:00")
    reissue_line(
        other.lines.get(), {"vendor_cost": "1000", "customer_charge": "2000", "reason": "x"}, seller
    )
    nov = profit_and_loss(*NOV, accountant).current
    dec = profit_and_loss(dt.date(2026, 12, 1), dt.date(2026, 12, 31), accountant).current
    assert (
        nov.total_sales == D("80000")
        and dec.total_sales == D("2000")
        and dec.total_vendor_costs == D("1000")
    )


def test_vat_note_cost_missing_and_net_loss(
    accountant, seller, customer, abc, cats, bank, time_machine
):
    from company.models import CompanySettings
    from company.services import clear_settings_cache

    time_machine.move_to("2026-11-20 10:00 +06:00")
    s = CompanySettings.load()
    s.vat_enabled = True
    s.save()
    clear_settings_cache()
    make_invoice(
        customer,
        seller,
        [visa_line("10000")],
        issue_date=dt.date(2026, 11, 2),
        due_date=dt.date(2026, 11, 2),
    )
    make_invoice(
        customer,
        seller,
        [ticket_line(abc, cost=None)],
        issue_date=dt.date(2026, 11, 2),
        due_date=dt.date(2026, 11, 2),
    )
    c = profit_and_loss(*NOV, accountant).current
    assert c.vat_note == D("13500") and c.total_sales == D("90000") and c.cost_missing == 1
    record_expense(
        {
            "spent_on": dt.date(2026, 9, 10),
            "category": cats["Utilities"],
            "amount": "1000",
            "paid_from": bank,
        },
        None,
        accountant,
    )
    pl = profit_and_loss(dt.date(2026, 9, 1), dt.date(2026, 9, 30), accountant)
    assert pl.is_loss and pl.current.net_profit == D("-1000")
    csv_text = "".join(to_csv(pl))
    assert csv_text.startswith("﻿") and "Net loss,-1000.00" in csv_text and "Period" in csv_text


def test_branches_add_up_and_comparison(
    accountant, seller, customer, abc, cats, bank, time_machine, make_user
):
    time_machine.move_to("2026-11-20 10:00 +06:00")
    ctg = BranchFactory(code="CTG")
    ctg_seller = make_user(perms=["sales.add_invoice", "sales.view_cost_price"], user_branch=ctg)
    make_invoice(
        customer,
        seller,
        [visa_line("3000")],
        issue_date=dt.date(2026, 11, 2),
        due_date=dt.date(2026, 11, 2),
    )
    make_invoice(
        customer,
        ctg_seller,
        [ticket_line(abc)],
        issue_date=dt.date(2026, 11, 12),
        due_date=dt.date(2026, 11, 12),
    )
    make_invoice(
        customer,
        seller,
        [visa_line("100")],
        issue_date=dt.date(2026, 11, 7),
        due_date=dt.date(2026, 11, 7),
    )
    whole = profit_and_loss(*NOV, accountant).current
    dhk = profit_and_loss(*NOV, accountant, branch=accountant.branch).current
    ctg_pl = profit_and_loss(*NOV, accountant, branch=ctg).current
    assert dhk.total_sales + ctg_pl.total_sales == whole.total_sales
    assert dhk.net_profit + ctg_pl.net_profit == whole.net_profit
    custom = profit_and_loss(dt.date(2026, 11, 10), dt.date(2026, 11, 19), accountant)
    assert (custom.comparison.start, custom.comparison.end) == (
        dt.date(2026, 10, 31),
        dt.date(2026, 11, 9),
    )
    assert custom.comparison.total_sales == D("3100")


def test_needs_permission(make_user):
    from core.exceptions import DomainError

    with pytest.raises(DomainError):
        profit_and_loss(*NOV, make_user())
