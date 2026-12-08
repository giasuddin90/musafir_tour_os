"""Demo investors, a bank loan with monthly instalments, and quarterly profit distributions."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from core.demo.context import DemoContext

DEMO_NOTE = "Demo investment"
INVESTORS = [
    # name, phone, amount, profit share %, months after the start
    ("Rahim Uddin Chowdhury", "+8801711900101", Decimal("2500000"), Decimal("30"), 0),
    ("Selina Hossain", "+8801811900202", Decimal("1500000"), Decimal("20"), 4),
]


def schedule_investments(ctx: DemoContext) -> None:
    """Investors join, the loan is taken and repaid, and finished quarters are distributed."""
    owner = ctx.users["owner"]
    for name, phone, amount, share, months in INVESTORS:
        day = ctx.workday_on_or_after(ctx.start + dt.timedelta(days=30 * months + 2))
        ctx.timeline.at(
            ctx.timeline.moment(day, 12), owner, _investor(ctx, name, phone, amount, share)
        )
    loan_day = ctx.workday_on_or_after(ctx.start + dt.timedelta(days=10))
    ctx.timeline.at(ctx.timeline.moment(loan_day, 13), owner, _loan(ctx))
    year, quarter = ctx.start.year, (ctx.start.month - 1) // 3
    while True:
        start = dt.date(year, quarter * 3 + 1, 1)
        if start > ctx.end:
            break
        end = (dt.date(year + (quarter == 3), (quarter + 1) % 4 * 3 + 1, 1)) - dt.timedelta(days=1)
        if start >= ctx.start and end <= ctx.end:
            ctx.timeline.at(ctx.timeline.moment(end, 21), owner, _distribute(ctx, start, end))
        year, quarter = (year + 1, 0) if quarter == 3 else (year, quarter + 1)


def _investor(ctx: DemoContext, name: str, phone: str, amount: Decimal, share: Decimal) -> Any:
    def action() -> None:
        from investments.services import add_investment, create_investor

        assert ctx.timeline.now is not None
        investor = create_investor({"name": name, "phone": phone}, ctx.users["owner"])
        add_investment(
            investor,
            {
                "amount": amount,
                "profit_share_percent": share,
                "invested_on": ctx.timeline.now.date(),
                "received_into": ctx.accounts["bank"],
                "note": DEMO_NOTE,
            },
            ctx.users["owner"],
        )
        ctx.counts["investments"] += 1

    return action


def _loan(ctx: DemoContext) -> Any:
    def action() -> None:
        from investments.services import create_loan

        assert ctx.timeline.now is not None
        loan = create_loan(
            {
                "direction": "TAKEN",
                "counterparty": "City Bank SME loan",
                "principal": Decimal("2000000"),
                "annual_interest_percent": Decimal("11"),
                "instalments": 24,
                "start_date": ctx.timeline.now.date(),
                "account": ctx.accounts["bank"],
                "branch": ctx.branches["DHK"],
                "note": "Demo loan",
            },
            ctx.users["owner"],
        )
        ctx.counts["loans"] += 1
        for instalment in loan.schedule.order_by("number"):
            day = ctx.workday_on_or_after(instalment.due_date)
            ctx.timeline.at(
                ctx.timeline.moment(day, 14), ctx.users["accounts"], _repay(ctx, instalment)
            )

    return action


def _repay(ctx: DemoContext, instalment: Any) -> Any:
    def action() -> None:
        from investments.services import record_instalment

        assert ctx.timeline.now is not None
        record_instalment(
            instalment,
            ctx.timeline.now.date(),
            ctx.accounts["bank"],
            ctx.reference("CBL"),
            ctx.users["accounts"],
        )
        ctx.counts["loan instalments"] += 1

    return action


def _distribute(ctx: DemoContext, start: dt.date, end: dt.date) -> Any:
    def action() -> None:
        from investments.models import DistributionRun
        from investments.services import (
            approve_distribution,
            mark_distribution_paid,
            prepare_distribution,
            quarter_bounds,
        )

        if DistributionRun.objects.filter(period_start__lte=end, period_end__gte=start).exists():
            return  # this period is already (being) distributed: leave it alone
        _s, _e, label = quarter_bounds(start)
        run = prepare_distribution(start, end, label, ctx.users["owner"])
        ctx.counts["profit distributions"] += 1
        if not run.distributions.exists() or run.net_profit <= 0:
            return  # stays a draft: nothing to share this quarter
        run = approve_distribution(run, ctx.users["owner"])
        mark_distribution_paid(run, ctx.accounts["bank"], end, ctx.users["accounts"])

    return action
