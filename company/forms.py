"""Company settings forms."""

from __future__ import annotations

import re
from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from company.models import Branch, CompanyProfile, CompanySettings, MessageTemplate
from core.forms import BootstrapModelForm

WEEKDAYS = [
    ("sat", _("Saturday")),
    ("sun", _("Sunday")),
    ("mon", _("Monday")),
    ("tue", _("Tuesday")),
    ("wed", _("Wednesday")),
    ("thu", _("Thursday")),
    ("fri", _("Friday")),
]
HOURS_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d$")


class CompanyProfileForm(BootstrapModelForm):
    """Company profile (FR-009)."""

    class Meta:
        model = CompanyProfile
        fields = [
            "name",
            "logo",
            "trade_licence_no",
            "iata_code",
            "atab_no",
            "address",
            "phone",
            "email",
            "website",
        ]
        widgets = {"address": forms.Textarea(attrs={"rows": 3})}
        labels = {
            "name": _("Company name"),
            "trade_licence_no": _("Trade licence no."),
            "iata_code": _("IATA code"),
            "atab_no": _("ATAB no."),
        }


class PreferencesForm(BootstrapModelForm):
    """VAT on/off and rate, SLA and alert windows (FR-014a)."""

    class Meta:
        model = CompanySettings
        fields = [
            "vat_enabled",
            "vat_rate",
            "lead_response_minutes",
            "follow_up_reminder_minutes",
            "passport_warning_months",
            "vendor_due_alert_days",
        ]
        labels = {
            "vat_enabled": _("Charge VAT on invoices"),
            "vat_rate": _("VAT rate (%)"),
            "lead_response_minutes": _("Lead response time (minutes)"),
            "follow_up_reminder_minutes": _("Follow-up reminder (minutes before)"),
            "passport_warning_months": _("Passport expiry warning (months)"),
            "vendor_due_alert_days": _("Vendor due alert (days before)"),
        }
        help_texts = {
            "vat_enabled": _("Applies only to invoices confirmed after the change."),
            "lead_response_minutes": _(
                "A new lead is reassigned if its owner doesn't answer in this many working minutes."
            ),
            "passport_warning_months": _("Flag passports that expire within this many months."),
        }


class BranchForm(BootstrapModelForm):
    """Branch with working hours per weekday (`09:30-18:00`, blank = closed)."""

    class Meta:
        model = Branch
        fields = ["name", "code", "address", "phone", "email", "is_active"]
        widgets = {"address": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        hours = self.instance.working_hours or {}
        for key, label in WEEKDAYS:
            span = hours.get(key)
            self.fields[f"hours_{key}"] = forms.CharField(
                label=label,
                required=False,
                initial="-".join(span) if span else "",
                help_text=_("e.g. 09:30-18:00; blank = closed"),
                widget=forms.TextInput(
                    attrs={"class": "form-control", "placeholder": "09:30-18:00"}
                ),
            )

    def clean_code(self) -> str:
        """Upper-case code."""
        return str(self.cleaned_data["code"]).strip().upper()

    def clean(self) -> dict[str, Any]:
        """Parse the working hours."""
        data = super().clean() or {}
        hours: dict[str, list[str]] = {}
        for key, _label in WEEKDAYS:
            value = (data.get(f"hours_{key}") or "").replace(" ", "")
            if not value:
                continue
            if not HOURS_RE.match(value):
                self.add_error(f"hours_{key}", _("Use HH:MM-HH:MM."))
                continue
            start, end = value.split("-")
            if end <= start:
                self.add_error(f"hours_{key}", _("Closing time must be after opening time."))
                continue
            hours[key] = [start, end]
        self.instance.working_hours = hours
        return data


class MessageTemplateForm(BootstrapModelForm):
    """English template with placeholder validation."""

    class Meta:
        model = MessageTemplate
        fields = ["key", "channel", "subject", "body", "whatsapp_template_name", "is_active"]
        widgets = {"body": forms.Textarea(attrs={"rows": 5})}
