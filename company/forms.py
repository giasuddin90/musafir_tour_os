"""Company settings forms."""

from __future__ import annotations

from django import forms
from django.utils.translation import gettext_lazy as _

from company.models import CompanyProfile, CompanySettings, MessageTemplate
from core.forms import BootstrapModelForm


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
                "A new lead is reassigned if its owner doesn't answer in this many minutes."
            ),
            "passport_warning_months": _("Flag passports that expire within this many months."),
        }


class MessageTemplateForm(BootstrapModelForm):
    """English template with placeholder validation."""

    class Meta:
        model = MessageTemplate
        fields = ["key", "channel", "subject", "body", "whatsapp_template_name", "is_active"]
        widgets = {"body": forms.Textarea(attrs={"rows": 5})}
