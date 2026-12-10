"""HR forms."""

from __future__ import annotations

from typing import Any

from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapForm, BootstrapModelForm, DateInput
from core.validators import validate_document
from hr.constants import AttendanceStatus
from hr.models import Employee, HRPolicy, LeaveType
from hr.services import WEEKDAY_CODES


class TimeInput(forms.TimeInput):
    """HTML time picker."""

    input_type = "time"

    def __init__(self, attrs: dict[str, Any] | None = None) -> None:
        super().__init__(attrs=attrs, format="%H:%M")


SALARY_FIELDS = [
    "basic_salary",
    "allowances",
    "fixed_deduction",
    "commission_percent",
    "bank_account",
]


class EmployeeForm(BootstrapModelForm):
    """Employee profile; salary fields only for users who may see salaries (US9-4)."""

    class Meta:
        model = Employee
        fields = [
            "code",
            "full_name",
            "user",
            "designation",
            "branch",
            "reports_to",
            "mobile",
            "email",
            "joined_on",
            "status",
            "left_on",
            "shift_start",
            "shift_end",
            *SALARY_FIELDS,
        ]
        widgets = {
            "joined_on": DateInput(),
            "left_on": DateInput(),
            "shift_start": TimeInput(),
            "shift_end": TimeInput(),
            "mobile": forms.TextInput(attrs={"type": "tel", "inputmode": "tel"}),
            "email": forms.EmailInput(attrs={"inputmode": "email"}),
        }
        labels = {
            "code": _("Employee ID"),
            "user": _("Sign-in (optional)"),
            "basic_salary": _("Basic salary (৳ / month)"),
            "allowances": _("Allowances (৳ / month)"),
            "fixed_deduction": _("Fixed deduction (৳ / month)"),
            "commission_percent": _("Sales commission (%)"),
        }

    def __init__(self, *args: Any, show_salary: bool = False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if not show_salary:
            for name in SALARY_FIELDS:
                self.fields.pop(name, None)
        linked = Employee.objects.exclude(user=None)
        if self.instance.pk:
            linked = linked.exclude(pk=self.instance.pk)
            self.fields["reports_to"].queryset = Employee.objects.exclude(  # type: ignore[attr-defined]
                pk=self.instance.pk
            )
        self.fields["user"].queryset = (  # type: ignore[attr-defined]
            get_user_model().objects.filter(is_active=True).exclude(pk__in=linked.values("user"))
        )
        self.fields["user"].help_text = _(
            "Link a staff sign-in for self check-in, leave and payslips."
        )

    def clean(self) -> dict[str, Any]:
        """Leaving needs a date; the reporting line cannot loop."""
        data = super().clean() or {}
        if data.get("status") == "LEFT" and not data.get("left_on"):
            self.add_error("left_on", _("Enter the last working day."))
        manager = data.get("reports_to")
        seen = set()
        while manager is not None and self.instance.pk:
            if manager.pk == self.instance.pk:
                self.add_error("reports_to", _("This reporting line loops back to the employee."))
                break
            if manager.pk in seen:
                break
            seen.add(manager.pk)
            manager = manager.reports_to
        return data


class EmployeeDocumentForm(BootstrapForm):
    """Upload a document to the employee profile."""

    title = forms.CharField(label=_("Title"), max_length=120)
    file = forms.FileField(
        label=_("File (PDF, JPEG or PNG)"),
        validators=[validate_document],
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,application/pdf"}),
    )


class AdvanceForm(BootstrapForm):
    """Salary advance."""

    given_on = forms.DateField(label=_("Given on"), widget=DateInput())
    amount = forms.DecimalField(label=_("Amount (৳)"), min_value=1, decimal_places=2)
    monthly_recovery = forms.DecimalField(
        label=_("Recover per month (৳)"), min_value=1, decimal_places=2
    )
    note = forms.CharField(label=_("Note"), required=False, max_length=200)


class SalesTargetForm(BootstrapForm):
    """Monthly sales target (FR-068)."""

    month = forms.DateField(
        label=_("Month"),
        widget=forms.DateInput(attrs={"type": "month"}, format="%Y-%m"),
        input_formats=["%Y-%m", "%Y-%m-%d"],
    )
    amount = forms.DecimalField(label=_("Target (৳)"), min_value=1, decimal_places=2)


class LeaveRequestForm(BootstrapForm):
    """Ask for leave (HR may choose the employee)."""

    employee = forms.ModelChoiceField(label=_("Employee"), queryset=Employee.objects.none())
    leave_type = forms.ModelChoiceField(
        label=_("Leave type"), queryset=LeaveType.objects.filter(is_active=True)
    )
    start_date = forms.DateField(label=_("First day"), widget=DateInput())
    end_date = forms.DateField(label=_("Last day"), widget=DateInput())
    reason = forms.CharField(label=_("Reason"), required=False, max_length=255)

    def __init__(self, *args: Any, employee: Any = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if employee is not None:
            del self.fields["employee"]
        else:
            from hr.services import active_employees

            self.fields["employee"].queryset = active_employees()  # type: ignore[attr-defined]

    def clean(self) -> dict[str, Any]:
        """Dates in order."""
        data = super().clean() or {}
        if (
            data.get("start_date")
            and data.get("end_date")
            and data["end_date"] < data["start_date"]
        ):
            self.add_error("end_date", _("The last day must be on or after the first day."))
        return data


WEEKDAY_LABELS = {
    "MON": _("Monday"),
    "TUE": _("Tuesday"),
    "WED": _("Wednesday"),
    "THU": _("Thursday"),
    "FRI": _("Friday"),
    "SAT": _("Saturday"),
    "SUN": _("Sunday"),
}


class LeaveTypeForm(BootstrapModelForm):
    """Leave type settings."""

    class Meta:
        model = LeaveType
        fields = ["name", "days_per_year", "is_paid", "is_active"]
        labels = {"is_paid": _("Paid leave"), "is_active": _("Active")}
        help_texts = {
            "days_per_year": _("Each person’s yearly allowance. Leave 0 for no limit."),
            "is_paid": _("Turn off for unpaid leave: payroll deducts one day’s pay per day."),
            "is_active": _("Inactive leave types can’t be asked for. Past leave keeps it."),
        }


class HRPolicyForm(BootstrapModelForm):
    """Company attendance and payroll rules."""

    weekend = forms.MultipleChoiceField(
        label=_("Weekly days off"),
        choices=[(c, WEEKDAY_LABELS[c]) for c in WEEKDAY_CODES],
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        required=False,
        help_text=_("Not counted as leave or absence."),
    )

    class Meta:
        model = HRPolicy
        fields = ["late_grace_minutes", "lates_per_deduction", "days_per_month", "weekend"]
        labels = {
            "late_grace_minutes": _("Late after (minutes)"),
            "lates_per_deduction": _("Late days per deduction"),
            "days_per_month": _("Days per month"),
        }
        # The model's help texts are not translated, so the form gives its own.
        help_texts = {
            "late_grace_minutes": _(
                "Minutes after the shift starts before a check-in counts as late."
            ),
            "lates_per_deduction": _(
                "Every this many late days in a month deducts one day’s basic salary. Leave 0 "
                "for no late deduction."
            ),
            "days_per_month": _("One day’s salary is the basic salary divided by this number."),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.initial["weekend"] = [c for c in (self.instance.weekend or "").split(",") if c]

    def clean_weekend(self) -> str:
        """Store as a comma list."""
        return ",".join(self.cleaned_data.get("weekend") or [])


class PayrollMonthForm(BootstrapForm):
    """Choose the month to prepare."""

    month = forms.DateField(
        label=_("Month"),
        widget=forms.DateInput(attrs={"type": "month"}, format="%Y-%m"),
        input_formats=["%Y-%m", "%Y-%m-%d"],
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("initial", {"month": timezone.localdate().replace(day=1)})
        super().__init__(*args, **kwargs)


class BiometricImportForm(BootstrapForm):
    """Device export upload."""

    file = forms.FileField(
        label=_("Device export (CSV)"),
        help_text=_("Columns: employee ID, date (YYYY-MM-DD), time (HH:MM). One row per punch."),
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
    )

    def clean_file(self) -> Any:
        """At most 2 MB."""
        upload = self.cleaned_data["file"]
        if upload.size > 2 * 1024 * 1024:
            raise forms.ValidationError(_("The file is larger than 2 MB."))
        return upload


ROW_STATUSES = [
    ("", _("From times")),
    (AttendanceStatus.ABSENT, AttendanceStatus.ABSENT.label),
    (AttendanceStatus.ON_LEAVE, AttendanceStatus.ON_LEAVE.label),
    (AttendanceStatus.HOLIDAY, AttendanceStatus.HOLIDAY.label),
]
