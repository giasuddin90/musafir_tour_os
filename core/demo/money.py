"""Demo running costs (rent, bills, ads, transport…) and weekly payments to vendors."""

from __future__ import annotations

import calendar
import datetime as dt
from decimal import Decimal
from typing import Any

from core.demo import data
from core.demo.context import DemoContext
from core.demo.data import DEMO_EMAIL_DOMAIN


def _months(ctx: DemoContext) -> list[tuple[dt.date, dt.date]]:
    """(first day, last day) of every month in the period, clipped to it."""
    result = []
    month = ctx.start.replace(day=1)
    while month <= ctx.end:
        last = month.replace(day=calendar.monthrange(month.year, month.month)[1])
        result.append((max(month, ctx.start), min(last, ctx.end)))
        month = last + dt.timedelta(days=1)
    return result


def _expense(
    ctx: DemoContext, category: str, branch: Any, amount: Decimal, key: str, payee: str
) -> Any:
    def action() -> None:
        from finance.services import record_expense

        assert ctx.timeline.now is not None
        record_expense(
            {
                "spent_on": ctx.timeline.now.date(),
                "category": ctx.categories[category],
                "amount": amount,
                "paid_from": ctx.account(key, branch),
                "payee": payee,
                "branch": branch,
            },
            by_user=ctx.users["accounts"],
        )
        ctx.counts["expenses"] += 1

    return action


def schedule_expenses(ctx: DemoContext) -> None:
    """Fixed monthly bills, a scatter of day-to-day costs and month-end bank charges."""
    rng = ctx.rng
    accounts = ctx.users["accounts"]
    for first, last in _months(ctx):
        for category, code, day, low, high, key, payees in data.MONTHLY_EXPENSES:
            on = first.replace(day=min(day, calendar.monthrange(first.year, first.month)[1]))
            on = ctx.workday_on_or_after(max(on, first))
            amount = data.round_to(rng.uniform(low, high), 100)
            branch = ctx.branches[code]
            action = _expense(ctx, category, branch, amount, key, rng.choice(payees))
            ctx.timeline.at(ctx.timeline.moment(on, 11, rng.randint(0, 59)), accounts, action)
        span = (last - first).days + 1
        for category, times, low, high, key, payees in data.RANDOM_EXPENSES:
            for _i in range(times):
                on = ctx.workday_on_or_after(first + dt.timedelta(days=rng.randrange(span)))
                code = "CTG" if rng.random() < 0.3 else "DHK"
                amount = data.round_to(rng.uniform(low, high), 50)
                action = _expense(
                    ctx, category, ctx.branches[code], amount, key, rng.choice(payees)
                )
                ctx.timeline.at(ctx.timeline.moment(on, rng.randint(11, 17)), accounts, action)
        charges = data.round_to(rng.uniform(*data.BANK_CHARGES), 10)
        action = _expense(
            ctx, "Bank & wallet charges", ctx.branches["DHK"], charges, "bank", "City Bank"
        )
        ctx.timeline.at(ctx.timeline.moment(last, 16), accounts, action)


def schedule_vendor_payments(ctx: DemoContext) -> None:
    """Every Sunday and Wednesday the vendor manager pays the demo lines that are due."""
    day = ctx.start
    while day <= ctx.end:
        if day.weekday() in (2, 6) and ctx.is_workday(day):
            ctx.timeline.at(
                ctx.timeline.moment(day, 12), ctx.users["vendors"], lambda: _pay_vendors(ctx)
            )
        day += dt.timedelta(days=1)


def _pay_vendors(ctx: DemoContext) -> None:
    from vendors.services import dues, record_vendor_payment

    assert ctx.timeline.now is not None
    today = ctx.timeline.now.date()
    manager = ctx.users["vendors"]
    for key in sorted(ctx.vendors):
        vendor = ctx.vendors[key]
        rows = [
            row
            for row in dues(vendor, within_days=2, today=today)
            if row.line.invoice.customer.email.endswith(f"@{DEMO_EMAIL_DOMAIN}")
        ]
        rows.sort(key=lambda r: (r.due_date, r.line.invoice.number, r.line.position))
        # About one line in ten is left unpaid for a while, so the dues page has something on it.
        allocations = [
            {"line": row.line, "amount": row.remaining} for row in rows if ctx.rng.random() < 0.9
        ]
        if not allocations:
            continue
        record_vendor_payment(
            vendor,
            {
                "amount": sum((a["amount"] for a in allocations), Decimal("0")),
                "method": "BANK_TRANSFER",
                "paying_account": ctx.accounts["bank"],
                "reference": ctx.reference("CBL"),
                "paid_on": today,
            },
            allocations,
            manager,
        )
        ctx.counts["vendor payments"] += 1
