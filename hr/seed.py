"""HR seed: leave types and policy always; with --demo an employee per demo staff member,
today's attendance and a few leave requests (so the HR & payroll page matches the prototype)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from hr.models import HRPolicy, LeaveType

LEAVE_TYPES = [
    # name, days per year, paid
    ("Casual leave", 10, True),
    ("Sick leave", 14, True),
    ("Annual leave", 20, True),
    ("Unpaid leave", 0, False),
]

# email → (employee code, basic, allowances, commission %, check-in today or status)
DEMO_EMPLOYEES: dict[str, tuple[str, int, int, str, str]] = {
    "owner@musafir.test": ("MT-001", 90000, 30000, "0", "09:05"),
    "salesmanager@musafir.test": ("MT-002", 45000, 15000, "0.5", "09:12"),
    "exec1@musafir.test": ("MT-003", 22000, 8000, "1", "09:48"),
    "exec2@musafir.test": ("MT-004", 22000, 8000, "1", "09:20"),
    "exec3@musafir.test": ("MT-005", 22000, 8000, "1", "09:26"),
    "operations@musafir.test": ("MT-006", 25000, 8000, "0", "LEAVE"),
    "accounts@musafir.test": ("MT-007", 28000, 9000, "0", "09:26"),
    "vendors@musafir.test": ("MT-008", 28000, 9000, "0", "09:58"),
    "hr@musafir.test": ("MT-009", 26000, 8000, "0", "09:15"),
    "support@musafir.test": ("MT-010", 18000, 6000, "0", "ABSENT"),
}


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Leave types and policy always; demo employees with --demo."""
    HRPolicy.load()
    for name, days, paid in LEAVE_TYPES:
        LeaveType.objects.get_or_create(
            name=name, defaults={"days_per_year": days, "is_paid": paid}
        )
    if context["demo"]:
        _demo(stdout)


def _demo(stdout: Any) -> None:
    from django.utils import timezone

    from hr import services
    from hr.constants import AttendanceStatus
    from hr.models import Employee, LeaveRequest
    from users.models import User

    today = timezone.localdate()
    by_email: dict[str, Employee] = {}
    for email, (code, basic, allowances, commission, _today) in DEMO_EMPLOYEES.items():
        user = User.objects.filter(email=email).select_related("staff_profile").first()
        if user is None or not hasattr(user, "staff_profile"):
            continue
        employee, _ = Employee.objects.get_or_create(
            code=code,
            defaults={
                "full_name": user.full_name,
                "user": user,
                "designation": user.staff_profile.designation or "Staff",
                "branch": user.staff_profile.branch,
                "email": user.email,
                "joined_on": today.replace(year=today.year - 1, day=1),
                "basic_salary": Decimal(basic),
                "allowances": Decimal(allowances),
                "commission_percent": Decimal(commission),
            },
        )
        by_email[email] = employee
    for email, employee in by_email.items():
        manager = User.objects.filter(pk=employee.user.staff_profile.reports_to_id).first()
        if manager and employee.reports_to is None:
            employee.reports_to = Employee.objects.filter(user=manager).first()
            employee.save()
    if not by_email or LeaveRequest.objects.exists():
        stdout.write("Demo employees ready.")
        return
    annual = LeaveType.objects.get(name="Annual leave")
    casual = LeaveType.objects.get(name="Casual leave")
    sick = LeaveType.objects.get(name="Sick leave")
    ops = by_email.get("operations@musafir.test")
    if ops:
        leave = services.request_leave(
            ops, casual, today, today + dt.timedelta(days=1), "Family event"
        )
        leave.status = "APPROVED"
        leave.save()
    if "exec2@musafir.test" in by_email:
        start = today + dt.timedelta(days=8)
        services.request_leave(
            by_email["exec2@musafir.test"],
            casual,
            start,
            start + dt.timedelta(days=1),
            "Family event",
        )
    if "support@musafir.test" in by_email:
        services.request_leave(
            by_email["support@musafir.test"], sick, today, today, "Fever, doctor’s note attached"
        )
    if "vendors@musafir.test" in by_email:
        start = today + dt.timedelta(days=26)
        services.request_leave(
            by_email["vendors@musafir.test"],
            annual,
            start,
            start + dt.timedelta(days=7),
            "Holiday in Sylhet",
        )
    now = timezone.localtime().time()
    for email, (_c, _b, _a, _p, today_value) in DEMO_EMPLOYEES.items():
        employee = by_email.get(email)
        if employee is None or today_value == "LEAVE":
            continue
        if today_value == "ABSENT":
            if now >= employee.shift_end:
                services.record_attendance(employee, today, status=AttendanceStatus.ABSENT)
            continue
        check_in = dt.time.fromisoformat(today_value)
        if check_in <= now:
            services.record_attendance(employee, today, check_in=check_in)
    stdout.write("Demo employees, attendance and leave requests ready.")
