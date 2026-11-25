"""T157: one year of data — profit & loss and expense report each under 10 s (SC-007)."""

import datetime as dt
import random
import time
import uuid
from decimal import Decimal as D

import pytest

from customers.tests.factories import CustomerFactory
from finance.models import Expense, ExpenseCategory
from finance.reports import expense_report, profit_and_loss
from finance.tests.factories import MoneyAccountFactory
from sales.models import Invoice, InvoiceLine
from vendors.tests.factories import VendorFactory

pytestmark = pytest.mark.django_db

LINES = 36_000
EXPENSES = 6_000


def test_one_year_reports_are_fast(accountant, branch):
    rng = random.Random(7)
    vendor = VendorFactory()
    customers = [CustomerFactory(branch=branch) for _ in range(50)]
    account = MoneyAccountFactory(kind="CASH")
    categories = [ExpenseCategory.objects.create(name=f"Cat {i}", sort_order=i) for i in range(13)]
    start = dt.date(2025, 1, 1)
    invoices = [
        Invoice(
            id=uuid.uuid4(),
            number=f"INV-DHK-2025-{i:05d}",
            customer=customers[i % 50],
            branch=branch,
            owner=accountant,
            issue_date=start + dt.timedelta(days=i % 365),
            due_date=start + dt.timedelta(days=i % 365),
            state="CONFIRMED",
        )
        for i in range(LINES // 3)
    ]
    Invoice.objects.bulk_create(invoices, batch_size=2000)
    types = ["AIR_TICKET", "VISA", "HOTEL", "HAJJ_UMRAH", "TOUR"]
    lines = []
    for inv in invoices:
        for pos in range(3):
            price = D(rng.randint(1000, 90000))
            lines.append(
                InvoiceLine(
                    invoice=inv,
                    position=pos,
                    service_type=types[(pos + rng.randint(0, 4)) % 5],
                    description="x",
                    quantity=1,
                    unit_price=price,
                    vendor=vendor if pos == 0 else None,
                    vendor_cost=price - D(1000) if pos == 0 else None,
                )
            )
    InvoiceLine.objects.bulk_create(lines, batch_size=4000)
    Expense.objects.bulk_create(
        [
            Expense(
                id=uuid.uuid4(),
                number=f"EXP-DHK-2025-{i:05d}",
                spent_on=start + dt.timedelta(days=i % 365),
                category=categories[i % 13],
                amount=D(rng.randint(100, 10000)),
                paid_from=account,
                branch=branch,
                owner=accountant,
            )
            for i in range(EXPENSES)
        ],
        batch_size=2000,
    )
    t0 = time.perf_counter()
    pl = profit_and_loss(start, dt.date(2025, 12, 31), accountant)
    pl_seconds = time.perf_counter() - t0
    t0 = time.perf_counter()
    report = expense_report(start, dt.date(2025, 12, 31), accountant)
    report_seconds = time.perf_counter() - t0
    assert pl.current.total_sales > 0 and report.total > 0
    assert pl_seconds < 10, pl_seconds
    assert report_seconds < 10, report_seconds
