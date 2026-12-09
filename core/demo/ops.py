"""Demo service cases: tickets held and issued, visa files moved through their stages, tasks."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

from core.demo import data
from core.demo.context import DemoContext

if TYPE_CHECKING:
    from core.demo.people import Story


def _case_for(line: Any) -> Any:
    from operations.models import ServiceCase

    return ServiceCase.objects.filter(invoice_line=line).first()


def schedule_cases(ctx: DemoContext, story: Story) -> None:
    """Operations picks up each case of a confirmed invoice."""
    officer = ctx.users["operations"]
    for line in story.invoice_lines:
        if line.service_type == "AIR_TICKET":
            ctx.timeline.at(ctx.later(0.5, 6), officer, _hold_ticket(ctx, line))
        else:
            ctx.timeline.at(ctx.later(4, 48), officer, _step(ctx, line))
        if ctx.rng.random() < 0.3:
            ctx.timeline.at(ctx.later(2, 30), story.seller, _task(ctx, line, story.seller))


def _hold_ticket(ctx: DemoContext, line: Any) -> Any:
    def action() -> None:
        from operations.services import set_booking_details

        case = _case_for(line)
        if case is None or not case.is_open or case.stage != "HOLD":
            return
        assert ctx.timeline.now is not None
        pnr = "".join(ctx.rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _i in range(6))
        set_booking_details(
            case, pnr, ctx.timeline.now + dt.timedelta(hours=48), ctx.users["operations"]
        )
        ctx.timeline.at(ctx.later(3, 30), ctx.users["operations"], _issue_ticket(ctx, line))

    return action


def _issue_ticket(ctx: DemoContext, line: Any) -> Any:
    def action() -> None:
        from operations.services import issue_ticket

        case = _case_for(line)
        if case is None or case.stage != "HOLD" or not case.is_open:
            return
        issue_ticket(case, f"157-{ctx.rng.randrange(10**9, 10**10)}", ctx.users["operations"])
        ctx.counts["tickets issued"] += 1
        travel = line.travel_date or ctx.end
        when = ctx.timeline.moment(ctx.workday_on_or_after(travel + dt.timedelta(days=1)), 11)
        ctx.timeline.at(when, ctx.users["operations"], _close(ctx, line))

    return action


def _close(ctx: DemoContext, line: Any) -> Any:
    def action() -> None:
        from operations.services import close_case

        case = _case_for(line)
        if case is not None and case.is_open:
            close_case(case, ctx.users["operations"])

    return action


def _step(ctx: DemoContext, line: Any) -> Any:
    """One stage forward; documents are checked first and the embassy decides at Decision."""

    def action() -> None:
        from operations import services
        from operations.constants import DECISION, DOCUMENTS, VERIFICATION, VOUCHER_TITLES

        officer = ctx.users["operations"]
        case = _case_for(line)
        if case is None or not case.is_open:
            return
        if case.service_type in VOUCHER_TITLES and not case.reference:
            # A made-up confirmation number, so the demo vouchers show one.
            services.update_case(case, {"reference": f"SAMPLE-CONF-{case.number[-5:]}"}, officer)
        if case.stage in (DOCUMENTS, VERIFICATION):
            for document in case.documents.filter(is_mandatory=True).order_by("position", "name"):
                if document.status != "VERIFIED":
                    services.set_verified(document, True, officer)
        if case.stage == DECISION:
            services.decide(case, ctx.rng.random() < 0.93, officer)
        else:
            services.advance(case, officer)
        case.refresh_from_db()
        if not case.is_open:
            ctx.counts["cases closed"] += 1
            return
        assert ctx.timeline.now is not None
        today = ctx.timeline.now.date()
        travel = case.travel_date or line.travel_date or today + dt.timedelta(days=30)
        left = len(case.stages) - services.stage_index(case)
        gap = max((travel - today).days / (left + 1), 1.0)
        ctx.timeline.at(ctx.later(gap * 18, gap * 30), officer, _step(ctx, line))

    return action


def _task(ctx: DemoContext, line: Any, seller: Any) -> Any:
    def action() -> None:
        from operations.services import complete_task, create_task

        assert ctx.timeline.now is not None
        officer = ctx.users["operations"]
        task = create_task(
            {
                "case": _case_for(line),
                "title": ctx.rng.choice(data.TASK_TITLES),
                "due_at": ctx.timeline.now + dt.timedelta(hours=ctx.rng.randint(24, 72)),
                "assigned_to": officer,
            },
            seller,
        )
        ctx.counts["tasks"] += 1
        if ctx.rng.random() < 0.85:
            ctx.timeline.at(ctx.later(4, 96), officer, lambda: complete_task(task, officer))

    return action
