"""HR models (data-model.md hr, FR-064…FR-068).

Salary figures live on `Employee`, `SalaryAdvance`, `PayrollRun` and `Payslip`; every screen that shows them
requires `hr.view_salary` (US9-4: salary is invisible to everyone without HR or Management rights).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext

from audit.mixins import AuditedModel
from company.models import SingletonModel
from core.models import SoftDeleteModel, TimeStampedModel, UUIDModel
from core.validators import UUIDUploadTo, validate_document
from hr.constants import (
    AttendanceSource,
    AttendanceStatus,
    EmploymentStatus,
    LeaveStatus,
    PayrollStatus,
)

ZERO = Decimal("0.00")


def _when(moment: dt.datetime | None) -> str:
    """A local date and time for device lists, or "Never"."""
    if moment is None:
        return str(gettext("Never"))
    return date_format(timezone.localtime(moment), "j M Y, H:i")


class HRPolicy(SingletonModel, TimeStampedModel, AuditedModel):
    """Company-wide attendance and payroll rules (one row)."""

    late_grace_minutes = models.PositiveIntegerField(
        default=0, help_text="Minutes after the shift start before a check-in counts as late."
    )
    lates_per_deduction = models.PositiveIntegerField(
        default=3,
        help_text="Every this many late days deducts one day's basic salary. 0 = no late deduction.",
    )
    weekend = models.CharField(
        max_length=40,
        default="FRI",
        help_text="Weekly days off, comma separated (MON … SUN). Not counted as leave or absence.",
    )
    days_per_month = models.PositiveIntegerField(
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(31)],
        help_text="One day's salary = basic salary ÷ this number.",
    )

    class Meta:
        verbose_name = "HR policy"
        verbose_name_plural = "HR policy"

    def __str__(self) -> str:
        return "HR policy"


class Employee(UUIDModel, SoftDeleteModel, AuditedModel):
    """An employee profile (FR-064). `user` links it to a staff sign-in when they have one."""

    code = models.CharField(
        max_length=20, unique=True, help_text="Also the ID on the biometric device."
    )
    full_name = models.CharField(max_length=150)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="employee",
    )
    designation = models.CharField(max_length=100)
    branch = models.ForeignKey("company.Branch", on_delete=models.PROTECT, related_name="employees")
    reports_to = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="direct_reports"
    )
    mobile = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    joined_on = models.DateField()
    left_on = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=10,
        choices=EmploymentStatus.choices,
        default=EmploymentStatus.ACTIVE,
        db_index=True,
    )
    shift_start = models.TimeField(default=dt.time(9, 30))
    shift_end = models.TimeField(default=dt.time(18, 0))
    # Salary structure (hidden without hr.view_salary).
    basic_salary = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    allowances = models.DecimalField(
        max_digits=12, decimal_places=2, default=ZERO, help_text="House rent, transport, mobile…"
    )
    fixed_deduction = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=ZERO,
        help_text="Monthly tax, provident fund or other fixed deduction.",
    )
    commission_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=ZERO,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="Share of the employee's fully paid sales each month.",
    )
    bank_account = models.CharField(max_length=60, blank=True)

    class Meta:
        ordering = ["full_name"]
        permissions = [
            ("view_salary", "Can see salaries, advances and payroll"),
            ("approve_leave", "Can approve or decline leave requests"),
            ("approve_payroll", "Can approve and pay a payroll run"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(basic_salary__gte=0) & Q(allowances__gte=0) & Q(fixed_deduction__gte=0),
                name="hr_employee_salary_not_negative",
            ),
            models.CheckConstraint(
                condition=Q(shift_end__gt=models.F("shift_start")), name="hr_employee_shift_order"
            ),
        ]

    def __str__(self) -> str:
        return self.full_name

    @property
    def gross_salary(self) -> Decimal:
        """Basic + allowances."""
        return self.basic_salary + self.allowances

    @property
    def is_active(self) -> bool:
        """Still employed."""
        return self.status == EmploymentStatus.ACTIVE


class EmployeeDocument(TimeStampedModel, AuditedModel):
    """CV, NID copy, contract… kept on the employee profile (FR-064)."""

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=120)
    file = models.FileField(upload_to=UUIDUploadTo("hr"), validators=[validate_document])
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class AttendanceRecord(TimeStampedModel, AuditedModel):
    """One employee-day (FR-065). Late / early flags are set against the employee's shift."""

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField(db_index=True)
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=AttendanceStatus.choices)
    is_late = models.BooleanField(default=False)
    left_early = models.BooleanField(default=False)
    source = models.CharField(
        max_length=10, choices=AttendanceSource.choices, default=AttendanceSource.MANUAL
    )
    note = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-date", "employee__full_name"]
        constraints = [
            models.UniqueConstraint(fields=["employee", "date"], name="hr_attendance_one_per_day")
        ]

    def __str__(self) -> str:
        return f"{self.employee} {self.date}: {self.status}"


class BiometricDevice(TimeStampedModel, AuditedModel):
    """A fingerprint terminal (ZKTeco F22) that pushes punches to `/iclock/` over ADMS.

    The serial number is the only thing the device sends to identify itself, so only registered,
    active serials are accepted; `allowed_ip` can pin the device to the office's public address.
    """

    name = models.CharField(max_length=80)
    serial_number = models.CharField(
        max_length=40, unique=True, help_text="Shown on the device under System info › Device info."
    )
    branch = models.ForeignKey(
        "company.Branch", on_delete=models.PROTECT, related_name="biometric_devices"
    )
    allowed_ip = models.GenericIPAddressField(
        null=True,
        blank=True,
        help_text="Optional. Accept this device only from the office's public IP address.",
    )
    is_active = models.BooleanField(default=True)
    # Connection state, written by the push endpoint with queryset.update() (not audited: it
    # changes every few seconds and is not a business fact).
    last_seen_at = models.DateTimeField(null=True, blank=True)
    last_ip = models.GenericIPAddressField(null=True, blank=True)
    attlog_stamp = models.CharField(
        max_length=20, blank=True, help_text="Last attendance-log stamp the device reported."
    )

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def last_seen_label(self) -> str:
        """When the device last called in, or "Never"."""
        return _when(self.last_seen_at)

    @property
    def last_punch_label(self) -> str:
        """Newest punch; needs the `last_punch` annotation from the device list."""
        return _when(getattr(self, "last_punch", None))


class AttendancePunch(TimeStampedModel):
    """One raw fingerprint punch as the device sent it.

    Kept so a day can be rebuilt from all its punches (first = check-in, last = check-out) however
    and in whatever order they arrive. Append-only device data, so not audited: the attendance day
    it produces is. `employee_code` is the device user ID, matched to `Employee.code` when the day
    is built; it is not a foreign key because a person can be enrolled on the device before (or
    without) an employee profile.
    """

    device = models.ForeignKey(BiometricDevice, on_delete=models.PROTECT, related_name="punches")
    employee_code = models.CharField(max_length=20)
    punched_at = models.DateTimeField()
    state = models.PositiveSmallIntegerField(default=0, help_text="Device state key (0 = in).")
    verify = models.PositiveSmallIntegerField(default=0, help_text="1 = fingerprint, 15 = face…")

    class Meta:
        ordering = ["-punched_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["device", "employee_code", "punched_at"], name="hr_punch_once_per_device"
            )
        ]
        indexes = [models.Index(fields=["employee_code", "punched_at"], name="hr_punch_code_time")]

    def __str__(self) -> str:
        return f"{self.employee_code} {self.punched_at:%Y-%m-%d %H:%M:%S}"


class LeaveType(TimeStampedModel, AuditedModel):
    """Casual, sick, annual, unpaid… `days_per_year = 0` means no quota."""

    name = models.CharField(max_length=60)
    days_per_year = models.PositiveIntegerField(default=0)
    is_paid = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(Lower("name"), name="hr_leavetype_name_ci_unique")]

    def __str__(self) -> str:
        return self.name


class LeaveRequest(UUIDModel, AuditedModel):
    """A leave request and its decision (FR-066). Balances are derived from approved requests."""

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leave_requests")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="requests")
    start_date = models.DateField()
    end_date = models.DateField()
    days = models.PositiveIntegerField()
    reason = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=10, choices=LeaveStatus.choices, default=LeaveStatus.PENDING, db_index=True
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-start_date", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=models.F("start_date")), name="hr_leave_dates_order"
            ),
            models.CheckConstraint(condition=Q(days__gt=0), name="hr_leave_days_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.employee} · {self.leave_type} · {self.start_date}"

    def covers(self, day: dt.date) -> bool:
        """True when `day` falls inside the request."""
        return self.start_date <= day <= self.end_date


class SalaryAdvance(TimeStampedModel, AuditedModel):
    """Money advanced to an employee, recovered from payslips in monthly instalments."""

    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="advances")
    given_on = models.DateField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    monthly_recovery = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-given_on"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0) & Q(monthly_recovery__gt=0),
                name="hr_advance_amounts_positive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.employee} {self.given_on} {self.amount}"


class SalesTarget(TimeStampedModel, AuditedModel):
    """Monthly sales target per employee (FR-068)."""

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="sales_targets")
    month = models.DateField(help_text="First day of the month.")
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["-month"]
        constraints = [
            models.UniqueConstraint(fields=["employee", "month"], name="hr_salestarget_unique"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="hr_salestarget_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.employee} {self.month:%b %Y}"


class PayrollRun(UUIDModel, AuditedModel):
    """One month's payroll for the whole company (FR-067)."""

    month = models.DateField(unique=True, help_text="First day of the month.")
    status = models.CharField(
        max_length=10, choices=PayrollStatus.choices, default=PayrollStatus.DRAFT, db_index=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_from = models.ForeignKey(
        "finance.MoneyAccount",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="payroll_runs",
    )
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    expenses = models.ManyToManyField("finance.Expense", blank=True, related_name="payroll_runs")

    class Meta:
        ordering = ["-month"]

    def __str__(self) -> str:
        return f"Payroll {self.month:%B %Y}"

    def totals(self) -> dict[str, Any]:
        """Sums over the payslips (shown on the payroll card)."""
        from django.db.models import Count, Sum

        fields = [
            "basic",
            "allowances",
            "commission",
            "gross",
            "unpaid_leave_deduction",
            "late_deduction",
            "advance_recovery",
            "fixed_deduction",
            "net",
        ]
        agg = self.payslips.aggregate(n=Count("pk"), **{f: Sum(f) for f in fields})
        totals = {k: (v if v is not None else ZERO) for k, v in agg.items()}
        totals["salary"] = totals["basic"] + totals["allowances"]
        totals["deductions"] = totals["gross"] - totals["net"]
        return totals


class Payslip(TimeStampedModel):
    """One employee's figures in a payroll run (a snapshot; recalculated only while Draft)."""

    run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="payslips")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="payslips")
    branch = models.ForeignKey("company.Branch", on_delete=models.PROTECT, related_name="+")
    designation = models.CharField(max_length=100)
    basic = models.DecimalField(max_digits=12, decimal_places=2)
    allowances = models.DecimalField(max_digits=12, decimal_places=2)
    sales_total = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO)
    commission = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    gross = models.DecimalField(max_digits=12, decimal_places=2)
    present_days = models.PositiveIntegerField(default=0)
    late_days = models.PositiveIntegerField(default=0)
    paid_leave_days = models.PositiveIntegerField(default=0)
    unpaid_leave_days = models.PositiveIntegerField(default=0)
    unpaid_leave_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    late_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    advance_recovery = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    fixed_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    net = models.DecimalField(max_digits=12, decimal_places=2)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["employee__full_name"]
        constraints = [
            models.UniqueConstraint(fields=["run", "employee"], name="hr_payslip_one_per_run")
        ]

    def __str__(self) -> str:
        return f"{self.employee} · {self.run.month:%b %Y}"

    @property
    def total_deductions(self) -> Decimal:
        """All amounts taken off the gross."""
        return (
            self.unpaid_leave_deduction
            + self.late_deduction
            + self.advance_recovery
            + self.fixed_deduction
        )

    @property
    def salary_cost(self) -> Decimal:
        """What the month cost the company: gross less attendance deductions.

        Advance recoveries and fixed deductions (tax, PF) are still salary the company bears, so they stay in.
        """
        return self.gross - self.unpaid_leave_deduction - self.late_deduction
