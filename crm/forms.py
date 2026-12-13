"""CRM forms."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapForm, BootstrapModelForm, DateInput
from crm.constants import LeadScore, LeadService, LeadStage
from crm.models import AssignmentRule, CampaignTag, FollowUp, Lead, LeadSource, LossReason
from messaging.constants import LOGGED_CHANNELS, InteractionChannel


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
    source = forms.ModelChoiceField(
        label=_("Source"),
        queryset=LeadSource.objects.manual(),
        to_field_name="code",
        empty_label=None,  # opens on the first source (Phone call), as before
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
    campaign_tag = forms.ModelChoiceField(
        label=_("Campaign tag"),
        queryset=CampaignTag.objects.filter(is_active=True),
        required=False,
        empty_label=_("No campaign"),
    )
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

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # Active tags, plus the lead's own tag if it has since been switched off.
        current = Q(pk=self.instance.campaign_tag_id) if self.instance.campaign_tag_id else Q()
        self.fields["campaign_tag"].queryset = CampaignTag.objects.filter(  # type: ignore[attr-defined]  # noqa: E501
            Q(is_active=True) | current
        )
        self.fields["campaign_tag"].empty_label = _("No campaign")  # type: ignore[attr-defined]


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


def follow_up_time_choices() -> list[tuple[str, str]]:
    """Half-hour times from 07:00 to 23:00, the hours staff call customers back."""
    times = [dt.time(7 + step // 2, 30 * (step % 2)).strftime("%H:%M") for step in range(33)]
    return [(value, value) for value in times]


class FollowUpForm(BootstrapModelForm):
    """Schedule a follow-up: a date and a time from a list, then how and what about.

    A date and a time list replace one date-time picker: the browser's date-time popup has no
    button to close it, and a list of half hours is quicker to pick from.
    """

    due_date = forms.DateField(label=_("Date"), widget=DateInput())
    due_time = forms.TimeField(
        label=_("Time"), widget=forms.Select(choices=follow_up_time_choices())
    )

    class Meta:
        model = FollowUp
        fields = ["channel", "note", "assigned_to"]
        labels = {"channel": _("How"), "note": _("What to talk about")}
        widgets = {
            "note": forms.Textarea(
                attrs={"rows": 2, "placeholder": _("Send the Umrah price for 2 people.")}
            )
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        today = timezone.localdate()
        self.fields["due_date"].initial = today + dt.timedelta(days=1)
        self.fields["due_date"].widget.attrs["min"] = today.isoformat()
        self.fields["due_time"].initial = "11:00"
        if self.instance.pk:
            self._start_at_instance_time()
        self.fields["assigned_to"].queryset = get_user_model().objects.filter(is_active=True)  # type: ignore[attr-defined]  # noqa: E501
        self.fields["assigned_to"].required = False
        self.quick_dates = [
            (label, today + dt.timedelta(days=days))
            for label, days in (
                (_("Today"), 0),
                (_("Tomorrow"), 1),
                (_("In 3 days"), 3),
                (_("Next week"), 7),
            )
        ]

    def _start_at_instance_time(self) -> None:
        """Editing: start at the follow-up's own date and time (company time zone).

        A time off the half-hour list (set before the list existed) is added to it, so the
        form shows the saved time instead of silently moving it.
        """
        local = timezone.localtime(self.instance.due_at)
        value = local.strftime("%H:%M")
        self.fields["due_date"].initial = local.date()
        self.fields["due_time"].initial = value
        widget = self.fields["due_time"].widget
        if value not in {choice for choice, _label in widget.choices}:
            widget.choices = sorted([*widget.choices, (value, value)])

    def clean(self) -> dict[str, Any]:
        """Join the date and time into `due_at` (company time zone); it must be in the future."""
        cleaned: dict[str, Any] = super().clean() or {}
        day, time = cleaned.get("due_date"), cleaned.get("due_time")
        if day and time:
            due_at = timezone.make_aware(dt.datetime.combine(day, time))
            if due_at <= timezone.now():
                self.add_error("due_time", _("Choose a time later than now."))
            else:
                cleaned["due_at"] = due_at
        return cleaned


class FollowUpDoneForm(BootstrapForm):
    """Close a follow-up with its outcome."""

    outcome = forms.CharField(
        label=_("Outcome"), required=False, widget=forms.Textarea(attrs={"rows": 2})
    )


class LeadNoteForm(BootstrapForm):
    """A call, meeting or note staff write on a lead's Notes card."""

    kind = forms.ChoiceField(
        label=_("Type"),
        choices=[(channel.value, channel.label) for channel in LOGGED_CHANNELS],
        initial=InteractionChannel.NOTE,
        widget=forms.RadioSelect,
    )
    text = forms.CharField(
        label=_("What happened?"),
        max_length=2000,
        error_messages={"required": _("Write what happened, then save.")},
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": _("Talked on the phone. They will decide by Friday."),
            }
        ),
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
        widgets = {"pool": forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"})}
        labels = {
            "pool": _("Staff pool"),
            "response_minutes": _("Response time (minutes)"),
            "is_active": _("Active"),
        }
        # The model's help texts are not translated, so the form gives its own.
        help_texts = {
            "priority": _("Lower numbers are checked first."),
            "service": _("Leave blank to match any service."),
            "branch": _("Leave blank to match any branch."),
            "strategy": _(
                "Round robin takes turns through the pool. Fixed user always picks the first "
                "active person in it."
            ),
            "pool": _("Only active staff get leads."),
            "response_minutes": _(
                "A new lead moves to the next person if its owner doesn't answer in this many "
                "working minutes. Leave blank for the company default."
            ),
        }


ORDER_LABELS = {"sort_order": _("Order"), "is_active": _("Active")}
ORDER_HELP = _("Lower numbers come first in the lists staff pick from.")


class LeadSourceForm(BootstrapModelForm):
    """Lead source settings. The code is made from the name once; system sources stay on."""

    class Meta:
        model = LeadSource
        fields = ["name", "sort_order", "is_active"]
        labels = ORDER_LABELS
        help_texts = {"sort_order": ORDER_HELP}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.is_system:
            self.fields["is_active"].disabled = True
            self.fields["is_active"].help_text = _(
                "WhatsApp and Messenger leads are made by the inbox, so this source stays on."
            )


class CampaignTagForm(BootstrapModelForm):
    """Campaign tag settings."""

    class Meta:
        model = CampaignTag
        fields = ["name", "sort_order", "is_active"]
        labels = ORDER_LABELS
        help_texts = {"sort_order": ORDER_HELP}


class LossReasonForm(BootstrapModelForm):
    """Loss reason settings."""

    class Meta:
        model = LossReason
        fields = ["name", "sort_order", "is_active"]
        labels = ORDER_LABELS
        help_texts = {"sort_order": ORDER_HELP}
