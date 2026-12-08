"""Demo HR: daily attendance, leave, salary advances, sales targets and month-end payroll.

Days that already have an attendance record, months that already have a payroll run or a sales
target, are skipped: the demo only adds what is missing and never changes existing HR rows.
"""

from __future__ import annotations

import calendar
import datetime as dt
from typing import Any

from django.db import transaction

from core.demo import data
from core.demo.context import DemoContext
from core.exceptions import DomainError

SELLER_EMAILS = ("exec1", "exec2", "exec3", "salesmanager")


def _employed(employee: Any, day: dt.date) -> bool:
    return employee.joined_on <= day and (employee.left_on is None or employee.left_on >= day)


def schedule_staff(ctx: DemoContext) -> None:
    """Plan every HR event of the period."""
    from hr.services import working_days

    for day in working_days(ctx.start, ctx.end):
        ctx.timeline.at(ctx.timeline.moment(day, 19, 45), ctx.users["hr"], _attendance(ctx, day))
    _schedule_leave(ctx)
    _schedule_advances(ctx)
    month = ctx.start.replace(day=1)
    while month <= ctx.end:
        last = month.replace(day=calendar.monthrange(month.year, month.month)[1])
        first_day = ctx.workday_on_or_after(max(month, ctx.start))
        ctx.timeline.at(
            ctx.timeline.moment(first_day, 10), ctx.users["salesmanager"], _targets(ctx, month)
        )
        if month >= ctx.start and last <= ctx.end:
            ctx.timeline.at(
                ctx.timeline.moment(last, 20, 30), ctx.users["hr"], _payroll(ctx, month)
            )
        month = last + dt.timedelta(days=1)


def _attendance(ctx: DemoContext, day: dt.date) -> Any:
    def action() -> None:
        from hr.models import AttendanceRecord
        from hr.services import approved_leave_on, record_attendance

        rng = ctx.rng
        hr_user = ctx.users["hr"]
        for employee in ctx.employees:
            if not _employed(employee, day):
                continue
            if AttendanceRecord.objects.filter(employee=employee, date=day).exists():
                continue
            if approved_leave_on(employee, day):
                record_attendance(employee, day, by_user=hr_user)
                continue
            roll = rng.random()
            if roll < 0.025:
                record_attendance(employee, day, status="ABSENT", by_user=hr_user)
                continue
            start = dt.datetime.combine(day, employee.shift_start)
            minutes = rng.randint(20, 65) if roll < 0.13 else rng.randint(-30, 8)
            check_in = (start + dt.timedelta(minutes=minutes)).time()
            check_out = dt.time(rng.choice([18, 18, 18, 19]), rng.randint(0, 59))
            record_attendance(
                employee, day, check_in=check_in, check_out=check_out, by_user=hr_user
            )
        ctx.counts["attendance days"] += 1

    return action


def _schedule_leave(ctx: DemoContext) -> None:
    rng = ctx.rng
    span = (ctx.end - ctx.start).days + 1
    per_year = max(1, round(3 * span / 365))
    kinds = [("Casual leave", 1, 2, 50), ("Sick leave", 1, 1, 35), ("Annual leave", 3, 5, 15)]
    for employee in ctx.employees:
        for _i in range(rng.randint(max(0, per_year - 1), per_year + 1)):
            name, low, high, _w = data.pick(rng, [(k, k[3]) for k in kinds])
            start = ctx.workday_on_or_after(ctx.start + dt.timedelta(days=rng.randrange(span)))
            end = start + dt.timedelta(days=rng.randint(low, high) - 1)
            ask = start - dt.timedelta(days=0 if name == "Sick leave" else rng.randint(2, 10))
            ask = ctx.workday_on_or_after(max(ask, ctx.start, employee.joined_on))
            if ask > start or start < employee.joined_on:
                continue
            reason = rng.choice(data.LEAVE_REASONS)
            when = ctx.timeline.moment(ask, 9 if ask == start else 12, rng.randint(0, 59))
            ctx.timeline.at(when, employee.user, _leave(ctx, employee, name, start, end, reason))


def _leave(
    ctx: DemoContext, employee: Any, leave_type: str, start: dt.date, end: dt.date, reason: str
) -> Any:
    def action() -> None:
        from hr.services import request_leave

        try:
            with transaction.atomic():
                leave = request_leave(
                    employee, ctx.leave_types[leave_type], start, end, reason, employee.user
                )
        except DomainError:  # over the quota, or overlapping an existing request: skip it
            return
        ctx.counts["leave requests"] += 1
        approve = ctx.rng.random() < 0.9
        hr_user = ctx.users["hr"]
        decider = ctx.users["owner"] if employee.user_id == hr_user.pk else hr_user

        def decide() -> None:
            from hr.services import decide_leave

            leave.refresh_from_db()
            if leave.status != "PENDING":
                return
            try:
                with transaction.atomic():
                    decide_leave(leave, approve, decider)
            except DomainError:  # the balance ran out in the meantime
                return

        ctx.timeline.at(min(ctx.later(1, 20), ctx.timeline.moment(start, 9)), decider, decide)

    return action


def _schedule_advances(ctx: DemoContext) -> None:
    rng = ctx.rng
    span = (ctx.end - ctx.start).days + 1
    staff = [e for e in ctx.employees if e.user and e.user.email.split("@")[0] != "owner"]
    for _i in range(max(1, round(3 * span / 365))):
        if not staff:
            return
        employee = rng.choice(staff)
        day = ctx.workday_on_or_after(ctx.start + dt.timedelta(days=rng.randrange(span)))
        if day < employee.joined_on:
            continue
        amount = data.round_to(rng.uniform(10000, 30000), 1000)

        def action(employee: Any = employee, amount: Any = amount) -> None:
            from hr.services import record_advance

            record_advance(
                employee,
                {"amount": amount, "monthly_recovery": 5000, "note": "Family need"},
                ctx.users["hr"],
            )
            ctx.counts["salary advances"] += 1

        ctx.timeline.at(ctx.timeline.moment(day, 15), ctx.users["hr"], action)


def _targets(ctx: DemoContext, month: dt.date) -> Any:
    def action() -> None:
        from hr.models import SalesTarget
        from hr.services import set_sales_target

        for employee in ctx.employees:
            if not employee.user or employee.user.email.split("@")[0] not in SELLER_EMAILS:
                continue
            if (
                not _employed(employee, month)
                or SalesTarget.objects.filter(employee=employee, month=month).exists()
            ):
                continue
            set_sales_target(
                employee, month, data.round_to(ctx.rng.uniform(500000, 1200000), 50000)
            )
            ctx.counts["sales targets"] += 1

    return action


def _payroll(ctx: DemoContext, month: dt.date) -> Any:
    def action() -> None:
        from hr.models import Employee, PayrollRun
        from hr.services import approve_payroll, mark_payroll_paid, prepare_payroll

        if PayrollRun.objects.filter(month=month).exists():
            return  # a real payroll for this month exists: leave it alone
        last = month.replace(day=calendar.monthrange(month.year, month.month)[1])
        if not any(_employed(e, last) or _employed(e, month) for e in Employee.objects.all()):
            return  # nobody to pay that month
        run = prepare_payroll(month, ctx.users["hr"])
        run = approve_payroll(run, ctx.accounts["bank"], ctx.users["owner"])
        mark_payroll_paid(run, ctx.users["accounts"])
        ctx.counts["payroll runs"] += 1

    return action
