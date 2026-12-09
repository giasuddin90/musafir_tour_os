"""`manage.py seed_demo`: a year of demo data, added through the services, only on request."""

from __future__ import annotations

import datetime as dt
from io import StringIO
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.apps import apps
from django.core.management import CommandError, call_command
from django.db import transaction

DHAKA = ZoneInfo("Asia/Dhaka")
# The demo company is created on 15 Jul 2026, so demo employees joined on 1 Jul 2025.
COMPANY_DAY = dt.datetime(2026, 7, 15, 11, 0, tzinfo=DHAKA)
RUN_DAY = dt.datetime(2026, 7, 20, 11, 0, tzinfo=DHAKA)
ARGS = ["--months", "3", "--until", "2026-06-30", "--no-input"]


@pytest.fixture
def demo_company(db: Any, settings: Any, tmp_path: Any) -> None:
    """`seed_release1 --demo` plus the CRM demo, as a developer machine has them."""
    settings.BASE_DIR = tmp_path  # `.env.demo` goes to the temp folder, not the project
    settings.DEBUG = True
    with time_machine.travel(COMPANY_DAY, tick=False):
        call_command("seed_release1", "--demo", stdout=StringIO())
        call_command("seed_demo_crm", stdout=StringIO())


def run(*args: str) -> str:
    """Run `seed_demo` on RUN_DAY and return what it printed."""
    out = StringIO()
    with time_machine.travel(RUN_DAY, tick=False):
        call_command("seed_demo", *args, stdout=out)
    return out.getvalue()


def snapshot() -> dict[str, dict[Any, dict[str, Any]]]:
    """Every row of every model (document counters excluded: they are meant to move on)."""
    rows: dict[str, dict[Any, dict[str, Any]]] = {}
    for model in apps.get_models():
        if model._meta.label in {"core.DocumentSequence", "sessions.Session"}:
            continue
        key = model._meta.pk.attname
        rows[model._meta.label] = {r[key]: r for r in model._base_manager.values()}
    return rows


def business_figures() -> dict[str, list[Any]]:
    """What the seed produced, without random ids or timestamps."""
    from finance.models import Expense
    from sales.amounts import invoice_totals
    from sales.models import Invoice, Payment

    return {
        "invoices": [
            (i.number, i.customer.name, i.issue_date, invoice_totals(i).total)
            for i in Invoice.objects.order_by("number")
        ],
        "payments": [
            (p.number, p.amount, p.received_on, p.method)
            for p in Payment.objects.order_by("number")
        ],
        "expenses": [
            (e.number, e.amount, e.spent_on, e.category.name)
            for e in Expense.objects.order_by("number")
        ],
    }


def test_refuses_without_the_demo_company(db: Any, settings: Any) -> None:
    settings.DEBUG = True
    with pytest.raises(CommandError, match="seed_release1 --demo"):
        run(*ARGS)


def test_refuses_when_debug_is_off(demo_company: None, settings: Any) -> None:
    settings.DEBUG = False
    with pytest.raises(CommandError, match="--allow-non-debug"):
        run(*ARGS)


def test_refuses_real_message_providers(demo_company: None, settings: Any) -> None:
    settings.MESSAGING_PROVIDER = "meta"
    with pytest.raises(CommandError, match="console"):
        run(*ARGS)


@pytest.mark.parametrize(
    "args, message",
    [
        (["--months", "0"], "between 1 and 24"),
        (["--months", "25"], "between 1 and 24"),
        (["--until", "2026-08-01"], "cannot be in the future"),
    ],
)
def test_refuses_bad_ranges(demo_company: None, args: list[str], message: str) -> None:
    with pytest.raises(CommandError, match=message):
        run(*args, "--no-input")


def test_nothing_is_written_unless_confirmed(demo_company: None, monkeypatch: Any) -> None:
    from customers.models import Customer

    before = Customer.all_objects.count()
    monkeypatch.setattr("builtins.input", lambda prompt="": "no")
    out = run("--months", "3", "--until", "2026-06-30")
    assert "Cancelled" in out
    assert Customer.all_objects.count() == before


def test_adds_a_period_of_business_through_the_services(demo_company: None) -> None:
    from audit.models import AuditEntry
    from core.models import DocumentSequence
    from crm.models import Lead
    from finance.models import Expense
    from hr.models import AttendanceRecord, PayrollRun
    from operations.models import ServiceCase
    from sales.constants import InvoiceState
    from sales.models import Invoice, InvoiceLine, LineRefund, Payment
    from vendors.models import VendorPayment

    audit_before = AuditEntry.objects.count()
    out = run(*ARGS)

    assert "Demo data added" in out
    invoices = Invoice.objects.filter(
        state=InvoiceState.CONFIRMED, customer__email__endswith="@demo.musafir.test"
    )
    assert invoices.count() > 10
    assert Lead.objects.filter(stage="LOST").exists()
    assert Payment.objects.count() > 10
    assert LineRefund.objects.exists()
    assert VendorPayment.objects.exists()
    assert ServiceCase.objects.count() >= invoices.count()
    # Every demo line comes from the price list (Feature Scope 002).
    lines = InvoiceLine.objects.filter(invoice__in=invoices)
    assert lines.exists() and not lines.filter(service_item__isnull=True).exists()
    # Visa cases load a country checklist, not only the general one (Feature Scope 005).
    visa_cases = ServiceCase.objects.filter(service_type="VISA", checklist__isnull=False)
    assert visa_cases.exclude(checklist__name="General visa").exists()
    # Hotel, tour and Umrah cases carry a sample confirmation number for the voucher (003).
    assert ServiceCase.objects.filter(
        service_type="HOTEL", reference__startswith="SAMPLE-CONF-"
    ).exists()
    assert AttendanceRecord.objects.filter(date__lt=dt.date(2026, 7, 1)).count() > 100
    assert set(PayrollRun.objects.values_list("month", flat=True)) == {
        dt.date(2026, 4, 1),
        dt.date(2026, 5, 1),
        dt.date(2026, 6, 1),
    }
    # Every month has sales and expenses, all inside the period.
    for month in (4, 5, 6):
        assert invoices.filter(issue_date__month=month).exists()
        assert Expense.objects.filter(spent_on__month=month).exists()
    assert not invoices.filter(issue_date__gt=dt.date(2026, 6, 30)).exists()
    assert not invoices.filter(issue_date__lt=dt.date(2026, 4, 1)).exists()
    # Audit rows carry the event's date, not the day the command ran.
    assert AuditEntry.objects.count() > audit_before
    first = invoices.order_by("issue_date").first()
    confirmed = AuditEntry.objects.filter(object_id=str(first.pk), action="CONFIRM").get()
    assert confirmed.created_at.astimezone(DHAKA).date() == first.issue_date
    # Numbers are gapless: the counter equals the number of invoices of that branch and year.
    for seq in DocumentSequence.objects.filter(doc_type="INVOICE"):
        count = Invoice.all_objects.filter(branch=seq.branch, number__contains="-2026-").count()
        assert seq.last_number == count


def test_existing_rows_are_left_exactly_as_they_were(demo_company: None) -> None:
    before = snapshot()
    run(*ARGS)
    after = snapshot()
    for label, rows in before.items():
        for pk, row in rows.items():
            assert after[label].get(pk) == row, f"{label} {pk} changed"


def test_second_run_adds_nothing(demo_company: None) -> None:
    from customers.models import Customer

    run(*ARGS)
    count = Customer.all_objects.count()
    out = run(*ARGS)
    assert "already loaded" in out
    assert Customer.all_objects.count() == count


def test_same_seed_gives_the_same_data(demo_company: None) -> None:
    with transaction.atomic():
        run(*ARGS)
        first = business_figures()
        transaction.set_rollback(True)
    run(*ARGS)
    assert business_figures() == first
    assert first["invoices"]
