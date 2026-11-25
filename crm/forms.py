"""CRM forms."""

from __future__ import annotations

from typing import Any

from django import forms
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapForm, BootstrapModelForm, DateInput, DateTimeInput
from crm.constants import MANUAL_SOURCES, LeadScore, LeadService, LeadSource, LeadStage
from crm.models import AssignmentRule, FollowUp, Lead, LossReason


class ManualLeadForm(BootstrapForm):
    """Quick manual entry (phone, walk-in and other sources)."""

    contact_name = forms.CharField(label=_("Name"), max_length=150)
    contact_phone = forms.CharField(
        label=_("Phone"),
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"inputmode": "tel", "data-duplicate-check": "phone"}),
    )
    contact_email = forms.EmailField(
        label=_("Email"),
        required=False,
        widget=forms.EmailInput(attrs={"data-duplicate-check": "email"}),
    )
    passport = forms.CharField(
        label=_("Passport no."),
        required=False,
        max_length=20,
        widget=forms.TextInput(attrs={"data-duplicate-check": "passport"}),
    )
    source = forms.ChoiceField(
        label=_("Source"), choices=[(c, LeadSource(c).label) for c in MANUAL_SOURCES]
    )
    service = forms.ChoiceField(label=_("Service"), choices=LeadService.choices)
    destination = forms.CharField(label=_("Destination"), required=False)
    travel_date = forms.DateField(label=_("Travel date"), required=False, widget=DateInput())
    travellers_count = forms.IntegerField(label=_("Travellers"), required=False, min_value=1)
    budget = forms.DecimalField(
        label=_("Budget (৳)"), required=False, min_value=0, decimal_places=2
    )
    score = forms.ChoiceField(
        label=_("Score"), required=False, choices=[("", "—")] + list(LeadScore.choices)
    )
    referral_by = forms.CharField(label=_("Referred by"), required=False)
    campaign_tag = forms.CharField(label=_("Campaign tag"), required=False)
    auto_assign = forms.BooleanField(label=_("Assign by rule instead of to me"), required=False)

    def clean(self) -> dict[str, Any]:
        """A phone or email is needed to find the customer later."""
        data = super().clean() or {}
        if not data.get("contact_phone") and not data.get("contact_email"):
            raise forms.ValidationError(_("Enter a phone number or an email."))
        return data


class LeadEditForm(BootstrapModelForm):
    """Requirement details and score."""

    class Meta:
        model = Lead
        fields = [
            "service",
            "destination",
            "travel_date",
            "travellers_count",
            "budget",
            "score",
            "referral_by",
            "campaign_tag",
        ]
        widgets = {"travel_date": DateInput()}


class MoveStageForm(BootstrapForm):
    """Plain 'Move to stage' form (works without JavaScript)."""

    to_stage = forms.ChoiceField(label=_("Move to stage"), choices=LeadStage.choices)
    loss_reason = forms.ModelChoiceField(
        label=_("Loss reason"), queryset=LossReason.objects.filter(is_active=True), required=False
    )
    loss_note = forms.CharField(
        label=_("Note"), required=False, widget=forms.Textarea(attrs={"rows": 2})
    )


class AssignForm(BootstrapForm):
    """Manual (re)assignment."""

    user = forms.ModelChoiceField(
        label=_("Assign to"), queryset=get_user_model().objects.filter(is_active=True)
    )


class FollowUpForm(BootstrapModelForm):
    """Schedule a follow-up."""

    class Meta:
        model = FollowUp
        fields = ["due_at", "channel", "note", "assigned_to"]
        widgets = {"due_at": DateTimeInput(), "note": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["assigned_to"].queryset = get_user_model().objects.filter(is_active=True)  # type: ignore[attr-defined]  # noqa: E501
        self.fields["assigned_to"].required = False


class FollowUpDoneForm(BootstrapForm):
    """Close a follow-up with its outcome."""

    outcome = forms.CharField(
        label=_("Outcome"), required=False, widget=forms.Textarea(attrs={"rows": 2})
    )


class AssignmentRuleForm(BootstrapModelForm):
    """Assignment rule settings."""

    class Meta:
        model = AssignmentRule
        fields = [
            "name",
            "priority",
            "service",
            "branch",
            "strategy",
            "pool",
            "response_minutes",
            "is_active",
        ]
        widgets = {"pool": forms.CheckboxSelectMultiple}


class LossReasonForm(BootstrapModelForm):
    """Loss reason settings."""

    class Meta:
        model = LossReason
        fields = ["name", "sort_order", "is_active"]
