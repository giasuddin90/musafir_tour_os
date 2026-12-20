"""Vendor forms."""

from __future__ import annotations

from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from core.constants import PaymentMethod
from core.forms import BootstrapForm, BootstrapModelForm, DateInput
from finance.models import MoneyAccount
from vendors.constants import VendorBalanceDirection
from vendors.models import Vendor


class VendorForm(BootstrapModelForm):
    """Vendor details."""

    class Meta:
        model = Vendor
        fields = [
            "name",
            "vendor_type",
            "contact_person",
            "phone",
            "email",
            "address",
            "default_payment_days",
            "notes",
            "is_active",
        ]
        widgets = {
            "phone": forms.TextInput(
                attrs={"type": "tel", "inputmode": "tel", "autocomplete": "tel"}
            ),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "default_payment_days": forms.NumberInput(attrs={"inputmode": "numeric", "min": 0}),
            "address": forms.Textarea(attrs={"rows": 2}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }
        labels = {
            "name": _("Vendor name"),
            "default_payment_days": _("Payment terms (days)"),
            "is_active": _("Active: can be picked on new invoices"),
        }
        help_texts = {
            "contact_person": _("Who you call for bookings and payments."),
            "phone": _("With country code, e.g. +8801711000000."),
            "default_payment_days": _(
                "Days after the invoice date that a vendor cost falls due. "
                "Leave empty to make it due on the invoice date."
            ),
            "notes": _("Booking rules, bank details for payments, anything the team should know."),
        }


class NewVendorForm(VendorForm):
    """Vendor with an optional opening balance."""

    opening_direction = forms.ChoiceField(
        label=_("Opening balance"),
        required=False,
        choices=[("", _("No old due"))] + list(VendorBalanceDirection.choices),
    )
    opening_amount = forms.DecimalField(
        label=_("Amount (৳)"),
        required=False,
        min_value=0.01,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"inputmode": "decimal", "step": "0.01"}),
    )
    opening_as_of = forms.DateField(label=_("As of"), required=False, widget=DateInput())
    opening_note = forms.CharField(label=_("Note"), required=False)

    def clean(self) -> dict[str, Any]:
        """Amount and date when a direction is chosen."""
        data = super().clean() or {}
        if data.get("opening_direction") and not (
            data.get("opening_amount") and data.get("opening_as_of")
        ):
            raise forms.ValidationError(_("Enter the opening balance amount and as-of date."))
        return data


class VendorPaymentForm(BootstrapForm):
    """Payment to a vendor."""

    amount = forms.DecimalField(
        label=_("Amount (৳)"),
        min_value=0.01,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"inputmode": "decimal", "step": "0.01"}),
    )
    paid_on = forms.DateField(label=_("Paid on"), widget=DateInput())
    method = forms.ChoiceField(label=_("Method"), choices=PaymentMethod.choices)
    paying_account = forms.ModelChoiceField(
        label=_("Paid from"), queryset=MoneyAccount.objects.filter(is_active=True)
    )
    reference = forms.CharField(label=_("Reference"), required=False)
    note = forms.CharField(label=_("Note"), required=False)


class SettleRefundForm(BootstrapForm):
    """Vendor refund received or adjusted."""

    mode = forms.ChoiceField(
        label=_("Settlement"),
        choices=[("RECEIVED", _("Received as money")), ("ADJUSTED", _("Adjusted against balance"))],
    )
    settled_on = forms.DateField(label=_("Date"), widget=DateInput())
    method = forms.ChoiceField(label=_("Method"), choices=PaymentMethod.choices, required=False)
    account = forms.ModelChoiceField(
        label=_("Received into"),
        queryset=MoneyAccount.objects.filter(is_active=True),
        required=False,
        empty_label=_("Choose an account"),
    )
    reference = forms.CharField(label=_("Reference"), required=False)
