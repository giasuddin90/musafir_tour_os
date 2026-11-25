"""Refusal and edge branches of finance money code."""

import datetime as dt
from decimal import Decimal as D

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from core.constants import DataLevel, Module
from core.exceptions import DomainError
from finance import reports, services
from finance.models import Expense
from sales.tests.factories import make_invoice, visa_line

pytestmark = pytest.mark.django_db
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 30


def codes(fn, *a, **kw):
    with pytest.raises(DomainError) as err:
        fn(*a, **kw)
    return err.value.code


def test_record_and_update_paths(accountant, cats, bank, make_user, seller, customer):
    assert (
        codes(
            services.record_expense,
            {"category": cats["Utilities"], "amount": "0", "paid_from": bank},
            None,
            accountant,
        )
        == "AMOUNT_INVALID"
    )
    homeless = make_user(perms=["finance.add_expense"])
    homeless.staff_profile.delete()
    homeless = type(homeless).objects.get(pk=homeless.pk)
    assert (
        services.record_expense(
            {"category": cats["Utilities"], "amount": "1", "paid_from": bank}, None, homeless
        ).branch
        is not None
    )
    e = services.record_expense(
        {"category": cats["Utilities"], "amount": "100", "paid_from": bank}, None, accountant
    )
    assert (
        services.possible_duplicate_expenses(
            e.spent_on, "100", cats["Utilities"], "", exclude=e
        ).count()
        == 0
    )
    assert codes(services.update_expense, e, {"amount": "0"}, accountant) == "AMOUNT_INVALID"
    e = Expense.objects.get(pk=e.pk)
    assert (
        codes(
            services.update_expense,
            e,
            {"spent_on": timezone.localdate() + dt.timedelta(days=2)},
            accountant,
        )
        == "DATE_IN_FUTURE"
    )
    e = Expense.objects.get(pk=e.pk)
    inv = make_invoice(customer, seller, [visa_line()])
    services.update_expense(
        e,
        {
            "category": cats["Booking-related costs"],
            "invoice_line": inv.lines.get().pk,
            "receipt": SimpleUploadedFile("r.png", PNG),
        },
        accountant,
    )
    assert e.invoice_line == inv.lines.get() and e.receipt
    services.update_expense(e, {"invoice_line": None}, accountant)
    assert e.invoice_line is None


def test_report_filters_and_branch_scope(accountant, cats, bank, make_user, other_branch):
    e = services.record_expense(
        {"category": cats["Utilities"], "amount": "100", "paid_from": bank}, None, accountant
    )
    today = timezone.localdate()
    report = reports.expense_report(
        today.replace(day=1),
        today,
        accountant,
        branch=accountant.branch,
        category=cats["Utilities"],
        account=bank,
        owner=accountant,
    )
    assert report.total == D("100")
    csv_text = "".join(reports.to_csv(report))
    assert "Branch" in csv_text and e.number in csv_text
    branch_user = make_user(
        perms=["finance.view_profit_loss"],
        levels={Module.FINANCE: DataLevel.BRANCH},
        user_branch=other_branch,
    )
    assert reports.profit_branch(branch_user, None) == other_branch
    assert (
        codes(reports.profit_and_loss, today, today - dt.timedelta(days=1), accountant)
        == "RANGE_INVALID"
    )


def test_rows_dispatch(accountant, cats, bank, make_user):
    services.record_expense(
        {"category": cats["Utilities"], "amount": "100", "paid_from": bank, "note": "power"},
        None,
        accountant,
    )
    today = timezone.localdate()
    start = today.replace(day=1)
    assert (
        len(
            services.profit_and_loss_rows(
                "expenses", "", start, today, accountant, branch=accountant.branch
            )
        )
        == 1
    )
    assert services.profit_and_loss_rows("sales", "", start, today, accountant) == []
    assert (
        codes(reports.profit_and_loss_rows, "nope", "", start, today, accountant)
        == "FIGURE_UNKNOWN"
    )
    assert (
        codes(reports.profit_and_loss_rows, "sales", "", start, today, make_user()) == "FORBIDDEN"
    )
    assert services.expense_report(start, today, accountant).total == D("100")
    assert services.profit_and_loss(start, today, accountant).current.total_expenses == D("100")
    assert services.dashboard_counts(accountant, today)[0]["value"] == D("-100")


def test_pl_csv_with_service_rows(accountant, seller, customer, time_machine):
    time_machine.move_to("2026-11-20 10:00 +06:00")
    make_invoice(
        customer,
        seller,
        [visa_line()],
        issue_date=dt.date(2026, 11, 2),
        due_date=dt.date(2026, 11, 2),
    )
    pl = reports.profit_and_loss(dt.date(2026, 11, 1), dt.date(2026, 11, 30), accountant)
    text = "".join(reports.to_csv(pl))
    assert "Sales – Visa,3000.00" in text and "Net profit,3000.00" in text
