"""HR choices (Constitution II: no magic strings)."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class EmploymentStatus(models.TextChoices):
    """Whether the employee is still on the payroll."""

    ACTIVE = "ACTIVE", _("Active")
    LEFT = "LEFT", _("Left")


class AttendanceStatus(models.TextChoices):
    """Day status shown on the attendance sheet."""

    PRESENT = "PRESENT", _("Present")
    LATE = "LATE", _("Late")
    ABSENT = "ABSENT", _("Absent")
    ON_LEAVE = "ON_LEAVE", _("On leave")
    HOLIDAY = "HOLIDAY", _("Holiday")


class AttendanceSource(models.TextChoices):
    """Where the attendance record came from (FR-065)."""

    MANUAL = "MANUAL", _("Manual entry")
    MOBILE = "MOBILE", _("Mobile check-in")
    BIOMETRIC = "BIOMETRIC", _("Biometric device")


class LeaveStatus(models.TextChoices):
    """Leave request workflow (FR-066)."""

    PENDING = "PENDING", _("Pending")
    APPROVED = "APPROVED", _("Approved")
    DECLINED = "DECLINED", _("Declined")
    CANCELLED = "CANCELLED", _("Cancelled")


class PayrollStatus(models.TextChoices):
    """Monthly payroll run: Draft → Approved (expenses created) → Paid (payslips sent)."""

    DRAFT = "DRAFT", _("Draft")
    APPROVED = "APPROVED", _("Approved")
    PAID = "PAID", _("Paid")


# Chip tone per status, used by the templates (prototype chip colours).
STATUS_TONE: dict[str, str] = {
    AttendanceStatus.PRESENT: "success",
    AttendanceStatus.LATE: "warning",
    AttendanceStatus.ABSENT: "danger",
    AttendanceStatus.ON_LEAVE: "info",
    AttendanceStatus.HOLIDAY: "neutral",
    LeaveStatus.PENDING: "info",
    LeaveStatus.APPROVED: "success",
    LeaveStatus.DECLINED: "neutral",
    LeaveStatus.CANCELLED: "neutral",
    PayrollStatus.DRAFT: "neutral",
    PayrollStatus.APPROVED: "info",
    PayrollStatus.PAID: "success",
    EmploymentStatus.ACTIVE: "success",
    EmploymentStatus.LEFT: "neutral",
}

SALARY_EXPENSE_CATEGORY = "Salaries & wages"

# Biometric terminals (ZKTeco ADMS push). A device polls the server every few seconds while it is
# online, so one that has not called in for this long is reported as offline to HR.
DEVICE_SILENT_AFTER_MINUTES = 30
