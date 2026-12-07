"""HR services: attendance, leave, advances, commission and payroll (FR-064…FR-068).

Views stay thin; every business rule lives here and raises `DomainError` when it refuses.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Q, Sum
from django.utils import timezone

from core.dates import month_bounds
from core.exceptions import DomainError
from core.money import ZERO, percent_of, to_money
from hr.adms import RawPunch
from hr.constants import (
    DEVICE_SILENT_AFTER_MINUTES,
    SALARY_EXPENSE_CATEGORY,
    AttendanceSource,
    AttendanceStatus,
    EmploymentStatus,
    LeaveStatus,
    PayrollStatus,
)
from hr.models import (
    AttendancePunch,
    AttendanceRecord,
    BiometricDevice,
    Employee,
    HRPolicy,
    LeaveRequest,
    LeaveType,
    PayrollRun,
    Payslip,
    SalaryAdvance,
    SalesTarget,
)

WEEKDAY_CODES = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def policy() -> HRPolicy:
    """The company HR policy row."""
    return HRPolicy.load()  # type: ignore[no-any-return]


def weekend_days(pol: HRPolicy | None = None) -> set[int]:
    """Weekly days off as `date.weekday()` numbers."""
    pol = pol or policy()
    codes = [c.strip().upper() for c in (pol.weekend or "").split(",") if c.strip()]
    return {WEEKDAY_CODES.index(c) for c in codes if c in WEEKDAY_CODES}


def working_days(start: dt.date, end: dt.date, pol: HRPolicy | None = None) -> list[dt.date]:
    """Days from `start` to `end` (inclusive) that are not weekly days off."""
    off = weekend_days(pol)
    days = []
    day = start
    while day <= end:
        if day.weekday() not in off:
            days.append(day)
        day += dt.timedelta(days=1)
    return days


def active_employees(on: dt.date | None = None) -> Any:
    """Employees on the payroll on `on` (default today)."""
    on = on or timezone.localdate()
    return (
        Employee.objects.filter(joined_on__lte=on)
        .filter(Q(status=EmploymentStatus.ACTIVE) | Q(left_on__gte=on))
        .select_related("branch", "user", "reports_to")
    )


def employee_for(user: Any) -> Employee | None:
    """The employee profile linked to a sign-in, if any."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return Employee.objects.filter(user=user, status=EmploymentStatus.ACTIVE).first()


# --------------------------------------------------------------------------- attendance (FR-065)


def _late_and_early(
    employee: Employee, check_in: dt.time | None, check_out: dt.time | None, pol: HRPolicy
) -> tuple[bool, bool]:
    late = False
    if check_in is not None:
        start = dt.datetime.combine(dt.date.min, employee.shift_start) + dt.timedelta(
            minutes=pol.late_grace_minutes
        )
        late = check_in > start.time()
    early = check_out is not None and check_out < employee.shift_end
    return late, early


def approved_leave_on(employee: Employee, day: dt.date) -> LeaveRequest | None:
    """The approved leave covering `day`, if any."""
    return (
        LeaveRequest.objects.filter(
            employee=employee,
            status=LeaveStatus.APPROVED,
            start_date__lte=day,
            end_date__gte=day,
        )
        .select_related("leave_type")
        .first()
    )


def record_attendance(
    employee: Employee,
    day: dt.date,
    *,
    check_in: dt.time | None = None,
    check_out: dt.time | None = None,
    status: str = "",
    source: str = AttendanceSource.MANUAL,
    note: str = "",
    by_user: Any = None,
) -> AttendanceRecord:
    """Create or update the employee's record for `day`; late / early are worked out from the shift.

    With a check-in time the status is Present or Late. Without one, `status` must say why (Absent,
    On leave, Holiday); an approved leave on that day gives On leave automatically.
    """
    if day > timezone.localdate():
        raise DomainError("DATE_IN_FUTURE", "Attendance cannot be recorded for a future date.")
    if day < employee.joined_on:
        raise DomainError("BEFORE_JOINING", f"{employee} joined on {employee.joined_on:%d %b %Y}.")
    if check_out and not check_in:
        raise DomainError("CHECK_OUT_WITHOUT_IN", "Enter the check-in time before the check-out.")
    if check_in and check_out and check_out <= check_in:
        raise DomainError("CHECK_OUT_BEFORE_IN", "Check-out must be after check-in.")
    pol = policy()
    late, early = _late_and_early(employee, check_in, check_out, pol)
    final_status: str
    if check_in:
        final_status = AttendanceStatus.LATE if late else AttendanceStatus.PRESENT
    elif status in (AttendanceStatus.ABSENT, AttendanceStatus.ON_LEAVE, AttendanceStatus.HOLIDAY):
        final_status = status
    elif approved_leave_on(employee, day):
        final_status = AttendanceStatus.ON_LEAVE
    else:
        final_status = AttendanceStatus.ABSENT
    record, _created = AttendanceRecord.objects.update_or_create(
        employee=employee,
        date=day,
        defaults={
            "check_in": check_in,
            "check_out": check_out,
            "status": final_status,
            "is_late": late,
            "left_early": early,
            "source": source,
            "note": note,
            "recorded_by": by_user,
        },
    )
    return record


def self_check(user: Any, action: str) -> AttendanceRecord:
    """Mobile check-in / check-out for the signed-in employee (source = Mobile)."""
    employee = employee_for(user)
    if employee is None:
        raise DomainError("NO_EMPLOYEE", "Your sign-in is not linked to an employee profile.")
    now = timezone.localtime()
    today = now.date()
    current = now.time().replace(second=0, microsecond=0)
    existing = AttendanceRecord.objects.filter(employee=employee, date=today).first()
    if action == "in":
        if existing and existing.check_in:
            raise DomainError("ALREADY_IN", f"You checked in at {existing.check_in:%H:%M}.")
        return record_attendance(
            employee, today, check_in=current, source=AttendanceSource.MOBILE, by_user=user
        )
    if existing is None or existing.check_in is None:
        raise DomainError("NOT_IN", "Check in first.")
    if existing.check_out:
        raise DomainError("ALREADY_OUT", f"You checked out at {existing.check_out:%H:%M}.")
    return record_attendance(
        employee,
        today,
        check_in=existing.check_in,
        check_out=current,
        source=existing.source,
        note=existing.note,
        by_user=user,
    )


@dataclass
class ImportResult:
    """What a biometric import did."""

    saved: int = 0
    errors: list[str] = field(default_factory=list)


def import_biometric_csv(raw: bytes, by_user: Any) -> ImportResult:
    """Import a device export: rows of `employee code, date (YYYY-MM-DD), time (HH:MM)`.

    Several punches per person and day are allowed: the first is the check-in, the last the check-out.
    A header row is skipped. Unknown codes and bad rows are reported, the rest is saved.
    """
    result = ImportResult()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DomainError("BAD_FILE", "The file must be a UTF-8 CSV export.") from None
    punches: dict[tuple[str, dt.date], list[dt.time]] = defaultdict(list)
    for number, row in enumerate(csv.reader(io.StringIO(text)), start=1):
        cells = [c.strip() for c in row]
        if not any(cells):
            continue
        if len(cells) < 3:
            result.errors.append(f"Row {number}: expected code, date and time.")
            continue
        code, day_text, time_text = cells[:3]
        try:
            day = dt.date.fromisoformat(day_text)
            punch = dt.time.fromisoformat(time_text[:5])
        except ValueError:
            if number == 1:
                continue  # header row
            result.errors.append(f"Row {number}: date or time not understood.")
            continue
        punches[(code, day)].append(punch)
    employees = {e.code: e for e in Employee.objects.filter(code__in={k[0] for k in punches})}
    with transaction.atomic():
        for (code, day), times in sorted(punches.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            employee = employees.get(code)
            if employee is None:
                result.errors.append(f"{code}: no employee has this code.")
                continue
            times.sort()
            check_out = times[-1] if len(times) > 1 else None
            try:
                record_attendance(
                    employee,
                    day,
                    check_in=times[0],
                    check_out=check_out,
                    source=AttendanceSource.BIOMETRIC,
                    by_user=by_user,
                )
            except DomainError as err:
                result.errors.append(f"{code} {day}: {err.message}")
            else:
                result.saved += 1
    return result


# --------------------------------------------------------------------------- biometric push (ADMS)


def device_for_push(serial: str, ip: str | None) -> BiometricDevice | None:
    """The registered, active device with this serial number, if the request may speak for it.

    The push protocol has no signature, so the serial is checked against the register and, when the
    device is pinned to an address, so is the caller's IP.
    """
    serial = serial.strip().upper()
    if not serial:
        return None
    device = BiometricDevice.objects.filter(serial_number=serial, is_active=True).first()
    if device is None or (device.allowed_ip and device.allowed_ip != ip):
        return None
    return device


def mark_device_seen(device: BiometricDevice, ip: str | None, stamp: str = "") -> None:
    """Record that the device called in (a plain update: connection state is not audited)."""
    changes: dict[str, Any] = {"last_seen_at": timezone.now(), "last_ip": ip}
    if stamp.isdigit():
        changes["attlog_stamp"] = stamp[:20]
    BiometricDevice.objects.filter(pk=device.pk).update(**changes)


def store_punches(device: BiometricDevice, punches: list[RawPunch]) -> list[tuple[str, dt.date]]:
    """Save the device's punches (repeats are ignored) and return the employee-days they touch."""
    tz = timezone.get_current_timezone()
    rows = [
        AttendancePunch(
            device=device,
            employee_code=p.code,
            punched_at=timezone.make_aware(p.punched_at, tz),
            state=p.state,
            verify=p.verify,
        )
        for p in punches
    ]
    AttendancePunch.objects.bulk_create(rows, ignore_conflicts=True)
    return sorted({(p.code, p.punched_at.date()) for p in punches})


def rebuild_attendance_from_punches(days: list[tuple[str, dt.date]]) -> int:
    """Rebuild each employee-day from all its punches: first = check-in, last = check-out.

    Punches arrive one by one and from several devices, so the whole day is worked out again each
    time. A day HR entered by hand is left alone, and punches for unknown IDs, future days or days
    before joining are kept but not counted. Returns how many days were saved.
    """
    tz = timezone.get_current_timezone()
    employees = {e.code: e for e in Employee.objects.filter(code__in={code for code, _d in days})}
    saved = 0
    for code, day in days:
        employee = employees.get(code)
        if employee is None:
            continue
        existing = AttendanceRecord.objects.filter(employee=employee, date=day).first()
        if existing is not None and existing.source == AttendanceSource.MANUAL:
            continue
        start = timezone.make_aware(dt.datetime.combine(day, dt.time.min), tz)
        stamps = AttendancePunch.objects.filter(
            employee_code=code, punched_at__gte=start, punched_at__lt=start + dt.timedelta(days=1)
        ).values_list("punched_at", flat=True)
        times = sorted({timezone.localtime(stamp, tz).time() for stamp in stamps})
        if not times:
            continue
        try:
            record_attendance(
                employee,
                day,
                check_in=times[0],
                check_out=times[-1] if len(times) > 1 else None,
                source=AttendanceSource.BIOMETRIC,
            )
        except DomainError:
            continue
        saved += 1
    return saved


def alert_silent_devices() -> int:
    """Tell HR about active devices that stopped calling in (working days only, once a day each)."""
    from django.urls import reverse

    from core.constants import NotificationKind
    from core.models import Notification
    from core.services import notify_many
    from users.services import active_users_with_perm

    now = timezone.now()
    today = timezone.localdate()
    if today.weekday() in weekend_days():
        return 0
    cutoff = now - dt.timedelta(minutes=DEVICE_SILENT_AFTER_MINUTES)
    silent = BiometricDevice.objects.filter(is_active=True).filter(
        Q(last_seen_at__isnull=True) | Q(last_seen_at__lt=cutoff)
    )
    users = active_users_with_perm("hr.change_biometricdevice")
    reported = 0
    for device in silent:
        key = f"device-offline:{device.pk}:{today}"
        if Notification.objects.filter(dedupe_key=key).exists():
            continue
        if device.last_seen_at is None:
            text = f"{device.name} has never connected. Check its cloud server setting."
        else:
            seen = timezone.localtime(device.last_seen_at)
            text = f"{device.name} has not connected since {seen:%d %b %H:%M}. Check power and network."
        notify_many(users, NotificationKind.DEVICE_OFFLINE, text, reverse("hr:device-list"), key)
        reported += 1
    return reported


@dataclass
class DayRow:
    """One line of the attendance board."""

    employee: Employee
    record: AttendanceRecord | None
    status: str
    label: str
    tone: str
    leave: LeaveRequest | None = None


def attendance_board(day: dt.date, branch: Any = None) -> list[DayRow]:
    """Every active employee's status for `day` (missing records are worked out, not saved)."""
    from hr.constants import STATUS_TONE

    employees = active_employees(day)
    if branch:
        employees = employees.filter(branch=branch)
    records = {
        r.employee_id: r for r in AttendanceRecord.objects.filter(date=day, employee__in=employees)
    }
    leaves: dict[Any, LeaveRequest] = {}
    for approved in LeaveRequest.objects.filter(
        status=LeaveStatus.APPROVED, start_date__lte=day, end_date__gte=day, employee__in=employees
    ).select_related("leave_type"):
        leaves[approved.employee_id] = approved
    now = timezone.localtime()
    is_today = day == now.date()
    off_day = day.weekday() in weekend_days()
    rows = []
    for employee in employees:
        record = records.get(employee.pk)
        leave = leaves.get(employee.pk)
        if record is not None:
            status, label = record.status, record.get_status_display()
        elif leave is not None:
            status, label = AttendanceStatus.ON_LEAVE, str(AttendanceStatus.ON_LEAVE.label)
        elif off_day:
            status, label = AttendanceStatus.HOLIDAY, "Weekly off"
        elif is_today and now.time() < employee.shift_end:
            status, label = "", "Not in yet"
        else:
            status, label = AttendanceStatus.ABSENT, str(AttendanceStatus.ABSENT.label)
        rows.append(
            DayRow(employee, record, status, label, STATUS_TONE.get(status, "neutral"), leave)
        )
    return rows


# --------------------------------------------------------------------------- leave (FR-066)


def leave_days(start: dt.date, end: dt.date) -> int:
    """Working days in a leave (weekly days off are not counted)."""
    return len(working_days(start, end))


def leave_taken(employee: Employee, leave_type: LeaveType, year: int, exclude: Any = None) -> int:
    """Approved days of this type that start in `year`."""
    qs = LeaveRequest.objects.filter(
        employee=employee,
        leave_type=leave_type,
        status=LeaveStatus.APPROVED,
        start_date__year=year,
    )
    if exclude is not None:
        qs = qs.exclude(pk=exclude.pk)
    return qs.aggregate(t=Sum("days"))["t"] or 0


def leave_balances(employee: Employee, year: int | None = None) -> list[dict[str, Any]]:
    """Allowed, taken and remaining days per active leave type."""
    year = year or timezone.localdate().year
    rows = []
    for leave_type in LeaveType.objects.filter(is_active=True):
        taken = leave_taken(employee, leave_type, year)
        quota = leave_type.days_per_year
        rows.append(
            {
                "type": leave_type,
                "allowed": quota,
                "taken": taken,
                "remaining": max(quota - taken, 0) if quota else None,
            }
        )
    return rows


def _check_quota(
    employee: Employee, leave_type: LeaveType, start: dt.date, days: int, exclude: Any = None
) -> None:
    if not leave_type.days_per_year:
        return
    remaining = leave_type.days_per_year - leave_taken(employee, leave_type, start.year, exclude)
    if days > remaining:
        raise DomainError(
            "LEAVE_BALANCE_LOW",
            f"{employee} has {max(remaining, 0)} day(s) of {leave_type} left; this request needs {days}.",
        )


def request_leave(
    employee: Employee,
    leave_type: LeaveType,
    start: dt.date,
    end: dt.date,
    reason: str = "",
    by_user: Any = None,
) -> LeaveRequest:
    """File a leave request (balance and overlap are checked now and again on approval)."""
    if not leave_type.is_active:
        raise DomainError("LEAVE_TYPE_INACTIVE", "Choose an active leave type.")
    if end < start:
        raise DomainError("LEAVE_DATES", "The last day must be on or after the first day.")
    days = leave_days(start, end)
    if days == 0:
        raise DomainError("LEAVE_NO_WORKING_DAYS", "Those dates are all weekly days off.")
    overlap = LeaveRequest.objects.filter(
        employee=employee,
        status__in=[LeaveStatus.PENDING, LeaveStatus.APPROVED],
        start_date__lte=end,
        end_date__gte=start,
    )
    if overlap.exists():
        raise DomainError(
            "LEAVE_OVERLAP", "There is already a leave request for some of these days."
        )
    _check_quota(employee, leave_type, start, days)
    leave = LeaveRequest.objects.create(
        employee=employee,
        leave_type=leave_type,
        start_date=start,
        end_date=end,
        days=days,
        reason=reason.strip(),
        requested_by=by_user,
    )
    _notify_approvers(leave)
    return leave


def can_decide(user: Any, leave: LeaveRequest) -> bool:
    """HR approvers, or the employee's own manager; never the employee themself."""
    if leave.employee.user_id and leave.employee.user_id == getattr(user, "pk", None):
        return False
    if user.has_perm("hr.approve_leave"):
        return True
    manager = leave.employee.reports_to
    return bool(manager and manager.user_id and manager.user_id == user.pk)


def decide_leave(leave: LeaveRequest, approve: bool, by_user: Any, note: str = "") -> LeaveRequest:
    """Approve (balance re-checked) or decline a pending request; tells the employee."""
    from core.constants import NotificationKind
    from core.services import notify

    if leave.status != LeaveStatus.PENDING:
        raise DomainError("LEAVE_DECIDED", "This request has already been decided.")
    if not can_decide(by_user, leave):
        raise DomainError("FORBIDDEN", "You cannot decide this request.", status_code=403)
    if approve:
        _check_quota(leave.employee, leave.leave_type, leave.start_date, leave.days, exclude=leave)
    leave.status = LeaveStatus.APPROVED if approve else LeaveStatus.DECLINED
    leave.decided_by = by_user
    leave.decided_at = timezone.now()
    leave.decision_note = note.strip()
    leave.save()
    if leave.employee.user:
        notify(
            leave.employee.user,
            NotificationKind.LEAVE_DECIDED,
            f"Your {leave.leave_type} from {leave.start_date:%d %b} was {leave.get_status_display().lower()}.",
            "/hr/me/",
        )
    return leave


def cancel_leave(leave: LeaveRequest, by_user: Any) -> LeaveRequest:
    """The employee withdraws a request that has not started yet."""
    if leave.status not in (LeaveStatus.PENDING, LeaveStatus.APPROVED):
        raise DomainError("LEAVE_DECIDED", "Only pending or approved requests can be cancelled.")
    if leave.start_date <= timezone.localdate():
        raise DomainError("LEAVE_STARTED", "A leave that has started cannot be cancelled.")
    leave.status = LeaveStatus.CANCELLED
    leave.decided_by = by_user
    leave.decided_at = timezone.now()
    leave.save()
    return leave


def _notify_approvers(leave: LeaveRequest) -> None:
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission

    from core.constants import NotificationKind
    from core.services import notify_many

    perm = Permission.objects.get(content_type__app_label="hr", codename="approve_leave")
    users = set(
        get_user_model()
        .objects.filter(is_active=True)
        .filter(Q(role__group__permissions=perm) | Q(is_superuser=True))
        .distinct()
    )
    manager = leave.employee.reports_to
    if manager and manager.user and manager.user.is_active:
        users.add(manager.user)
    users.discard(leave.employee.user)
    notify_many(
        users,
        NotificationKind.LEAVE_REQUESTED,
        f"{leave.employee} asked for {leave.days} day(s) of {leave.leave_type} from {leave.start_date:%d %b}.",
        "/hr/leave/?status=PENDING",
        dedupe_key=f"leave:{leave.pk}",
    )


# --------------------------------------------------------------------------- advances, sales, targets


def record_advance(employee: Employee, data: dict[str, Any], by_user: Any) -> SalaryAdvance:
    """Record money advanced; it is recovered from payslips month by month."""
    amount = to_money(data.get("amount"))
    monthly = to_money(data.get("monthly_recovery"))
    if amount <= 0 or monthly <= 0:
        raise DomainError("AMOUNT_INVALID", "Amounts must be more than zero.")
    if monthly > amount:
        raise DomainError("RECOVERY_TOO_HIGH", "The monthly recovery cannot exceed the advance.")
    return SalaryAdvance.objects.create(
        employee=employee,
        given_on=data.get("given_on") or timezone.localdate(),
        amount=amount,
        monthly_recovery=monthly,
        note=(data.get("note") or "").strip(),
        recorded_by=by_user,
    )


def _recovered_before(employee: Employee, exclude_run: Any = None) -> Decimal:
    qs = Payslip.objects.filter(employee=employee).exclude(run__status=PayrollStatus.DRAFT)
    if exclude_run is not None:
        qs = qs.exclude(run=exclude_run)
    return qs.aggregate(t=Sum("advance_recovery"))["t"] or ZERO


def advance_outstanding(employee: Employee) -> Decimal:
    """Advances not yet recovered by an approved payroll."""
    given = employee.advances.aggregate(t=Sum("amount"))["t"] or ZERO
    return max(given - _recovered_before(employee), ZERO)


def advance_due(employee: Employee, month_end: dt.date, run: Any = None) -> Decimal:
    """This month's recovery: each open advance (oldest first) gives its monthly instalment."""
    recovered = _recovered_before(employee, exclude_run=run)
    due = ZERO
    for advance in employee.advances.filter(given_on__lte=month_end).order_by("given_on", "pk"):
        covered = min(recovered, advance.amount)
        recovered -= covered
        remaining = advance.amount - covered
        if remaining > 0:
            due += min(remaining, advance.monthly_recovery)
    return to_money(due)


def employee_sales(employee: Employee, start: dt.date, end: dt.date) -> Decimal:
    """Sales (VAT excluded) on the employee's confirmed, fully paid invoices issued in the period."""
    if employee.user_id is None:
        return ZERO
    from sales.constants import InvoiceStatus
    from sales.models import Invoice

    dec = DecimalField(max_digits=14, decimal_places=2)
    total = (
        Invoice.objects.confirmed()
        .with_totals()
        .filter(owner_id=employee.user_id, issue_date__gte=start, issue_date__lte=end)
        .filter(status=InvoiceStatus.PAID)
        .annotate(net_sale=ExpressionWrapper(F("total") - F("vat_amount"), output_field=dec))
        .aggregate(t=Sum("net_sale"))["t"]
    )
    return to_money(total or ZERO)


def set_sales_target(employee: Employee, month: dt.date, amount: Any) -> SalesTarget:
    """Create or change the target for a month (FR-068)."""
    amount = to_money(amount)
    if amount <= 0:
        raise DomainError("AMOUNT_INVALID", "The target must be more than zero.")
    target, _created = SalesTarget.objects.update_or_create(
        employee=employee, month=month.replace(day=1), defaults={"amount": amount}
    )
    return target


def target_progress(employee: Employee, month: dt.date) -> dict[str, Any] | None:
    """Target, achieved sales and percentage for a month, or None without a target."""
    start, end = month_bounds(month)
    target = SalesTarget.objects.filter(employee=employee, month=start).first()
    if target is None:
        return None
    achieved = employee_sales(employee, start, end)
    percent = int(achieved * 100 / target.amount) if target.amount else 0
    return {"target": target.amount, "achieved": achieved, "percent": percent, "month": start}


# --------------------------------------------------------------------------- payroll (FR-067)


def _unpaid_and_absence(
    employee: Employee, start: dt.date, end: dt.date, pol: HRPolicy
) -> tuple[int, int, int, int]:
    """(present days, late days, paid leave days, unpaid days) for the month."""
    approved = LeaveRequest.objects.filter(
        employee=employee,
        status=LeaveStatus.APPROVED,
        start_date__lte=end,
        end_date__gte=start,
    ).select_related("leave_type")
    paid_days: set[dt.date] = set()
    unpaid_days: set[dt.date] = set()
    for leave in approved:
        for day in working_days(max(leave.start_date, start), min(leave.end_date, end), pol):
            (paid_days if leave.leave_type.is_paid else unpaid_days).add(day)
    records = AttendanceRecord.objects.filter(employee=employee, date__gte=start, date__lte=end)
    present = late = 0
    for record in records:
        if record.status in (AttendanceStatus.PRESENT, AttendanceStatus.LATE):
            present += 1
            late += int(record.is_late)
        elif record.status == AttendanceStatus.ABSENT and record.date not in paid_days:
            unpaid_days.add(record.date)  # absent without leave is unpaid
    return present, late, len(paid_days), len(unpaid_days)


def calculate_payslip(employee: Employee, run: PayrollRun, pol: HRPolicy) -> dict[str, Any]:
    """Every figure of one employee's payslip for the run's month."""
    start, end = month_bounds(run.month)
    present, late, paid_leave, unpaid = _unpaid_and_absence(employee, start, end, pol)
    day_rate = employee.basic_salary / Decimal(pol.days_per_month)
    unpaid_deduction = to_money(day_rate * unpaid)
    late_deduction = ZERO
    if pol.lates_per_deduction:
        late_deduction = to_money(day_rate * (late // pol.lates_per_deduction))
    sales = employee_sales(employee, start, end)
    commission = (
        percent_of(sales, employee.commission_percent) if employee.commission_percent else ZERO
    )
    gross = to_money(employee.basic_salary + employee.allowances + commission)
    fixed = employee.fixed_deduction
    advance = advance_due(employee, end, run)
    # Never pay less than zero: the advance instalment shrinks first.
    room = gross - unpaid_deduction - late_deduction - fixed
    advance = max(min(advance, room), ZERO)
    net = max(to_money(room - advance), ZERO)
    return {
        "branch": employee.branch,
        "designation": employee.designation,
        "basic": employee.basic_salary,
        "allowances": employee.allowances,
        "sales_total": sales,
        "commission_percent": employee.commission_percent,
        "commission": commission,
        "gross": gross,
        "present_days": present,
        "late_days": late,
        "paid_leave_days": paid_leave,
        "unpaid_leave_days": unpaid,
        "unpaid_leave_deduction": unpaid_deduction,
        "late_deduction": late_deduction,
        "advance_recovery": advance,
        "fixed_deduction": fixed,
        "net": net,
    }


def prepare_payroll(month: dt.date, by_user: Any) -> PayrollRun:
    """Create the month's run (or recalculate it while Draft) with a payslip per employee."""
    start, end = month_bounds(month)
    if start > timezone.localdate():
        raise DomainError("MONTH_IN_FUTURE", "Payroll cannot be run for a future month.")
    with transaction.atomic():
        run, _created = PayrollRun.objects.select_for_update().get_or_create(
            month=start, defaults={"created_by": by_user}
        )
        if run.status != PayrollStatus.DRAFT:
            raise DomainError(
                "PAYROLL_LOCKED", "This payroll is already approved and cannot change."
            )
        pol = policy()
        employees = (
            Employee.objects.filter(joined_on__lte=end)
            .filter(Q(left_on__isnull=True) | Q(left_on__gte=start))
            .filter(Q(status=EmploymentStatus.ACTIVE) | Q(left_on__isnull=False))
            .select_related("branch")
        )
        keep = []
        for employee in employees:
            figures = calculate_payslip(employee, run, pol)
            Payslip.objects.update_or_create(run=run, employee=employee, defaults=figures)
            keep.append(employee.pk)
        run.payslips.exclude(employee_id__in=keep).delete()
    return run


def approve_payroll(run: PayrollRun, paid_from: Any, by_user: Any) -> PayrollRun:
    """Lock the run and book "Salaries & wages" expenses per branch so the P&L includes them."""
    from finance.models import ExpenseCategory
    from finance.services import record_expense

    if run.status != PayrollStatus.DRAFT:
        raise DomainError("PAYROLL_NOT_DRAFT", "Only a draft payroll can be approved.")
    if not run.payslips.exists():
        raise DomainError("PAYROLL_EMPTY", "This payroll has no payslips.")
    category = ExpenseCategory.objects.filter(name=SALARY_EXPENSE_CATEGORY, is_active=True).first()
    if category is None:
        raise DomainError(
            "CATEGORY_MISSING",
            f'Create the active expense category "{SALARY_EXPENSE_CATEGORY}" first.',
        )
    by_branch: dict[Any, Decimal] = defaultdict(lambda: ZERO)
    branches = {}
    for slip in run.payslips.select_related("branch"):
        by_branch[slip.branch_id] += slip.salary_cost
        branches[slip.branch_id] = slip.branch
    label = f"{run.month:%B %Y} payroll"
    with transaction.atomic():
        expenses = []
        for branch_id, amount in by_branch.items():
            if amount <= 0:
                continue
            expenses.append(
                record_expense(
                    {
                        "spent_on": timezone.localdate(),
                        "category": category,
                        "amount": amount,
                        "paid_from": paid_from,
                        "payee": label,
                        "note": f"Booked by HR when the {label} was approved.",
                        "branch": branches[branch_id],
                    },
                    by_user=by_user,
                )
            )
        run.status = PayrollStatus.APPROVED
        run.approved_by = by_user
        run.approved_at = timezone.now()
        run.paid_from = paid_from
        setattr(run, "_audit_action", "APPROVE")
        run.save()
        run.expenses.set(expenses)
    return run


def mark_payroll_paid(run: PayrollRun, by_user: Any) -> int:
    """Mark the run paid and send each employee with a sign-in their payslip; returns payslips sent."""
    from core.constants import NotificationKind
    from core.services import notify

    if run.status != PayrollStatus.APPROVED:
        raise DomainError("PAYROLL_NOT_APPROVED", "Approve the payroll before marking it paid.")
    now = timezone.now()
    with transaction.atomic():
        run.status = PayrollStatus.PAID
        run.paid_by = by_user
        run.paid_at = now
        run.save()
        sent = 0
        for slip in run.payslips.select_related("employee__user"):
            slip.sent_at = now
            slip.save(update_fields=["sent_at", "updated_at"])
            if slip.employee.user and notify(
                slip.employee.user,
                NotificationKind.PAYSLIP_READY,
                f"Your payslip for {run.month:%B %Y} is ready.",
                f"/hr/me/payslips/{slip.pk}/",
            ):
                sent += 1
    return sent


# --------------------------------------------------------------------------- overview and home cards


def overview(today: dt.date | None = None) -> dict[str, Any]:
    """Figures for the HR & payroll page (prototype HR-01)."""
    today = today or timezone.localdate()
    board = attendance_board(today)
    present = [r for r in board if r.status in (AttendanceStatus.PRESENT, AttendanceStatus.LATE)]
    late = [r for r in board if r.status == AttendanceStatus.LATE]
    away = [r for r in board if r.status in (AttendanceStatus.ON_LEAVE, AttendanceStatus.ABSENT)]
    absent = [r for r in board if r.status == AttendanceStatus.ABSENT]
    employees = active_employees(today)
    pending = LeaveRequest.objects.filter(status=LeaveStatus.PENDING).select_related(
        "employee", "leave_type"
    )
    return {
        "today": today,
        "board": board,
        "headcount": employees.count(),
        "branch_count": employees.values("branch").distinct().count(),
        "present": len(present),
        "late": len(late),
        "away": len(away),
        "absent": len(absent),
        "pending_leaves": list(pending.order_by("start_date")[:6]),
        "pending_count": pending.count(),
        "recent_decided": list(
            LeaveRequest.objects.filter(status__in=[LeaveStatus.APPROVED, LeaveStatus.DECLINED])
            .select_related("employee", "leave_type")
            .order_by("-decided_at")[:3]
        ),
        "run": PayrollRun.objects.filter(month=today.replace(day=1)).first(),
        "month": today.replace(day=1),
        "earliest_shift": min((e.shift_start for e in employees), default=dt.time(9, 30)),
    }


def dashboard_counts(user: Any, today: dt.date) -> list[dict[str, Any]]:
    """Home-page cards for HR viewers."""
    board = attendance_board(today)
    present = sum(1 for r in board if r.status in (AttendanceStatus.PRESENT, AttendanceStatus.LATE))
    pending = LeaveRequest.objects.filter(status=LeaveStatus.PENDING).count()
    return [
        {"label": "Present today", "value": present, "url": "/hr/attendance/"},
        {"label": "Leave requests", "value": pending, "url": "/hr/leave/?status=PENDING"},
    ]
