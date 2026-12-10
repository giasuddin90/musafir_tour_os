"""Operations forms."""

from __future__ import annotations

from typing import Any

from django import forms
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapForm, BootstrapModelForm, DateInput, DateTimeInput
from core.validators import validate_document
from operations.models import ChecklistItem, ChecklistTemplate, ServiceCase


def staff_choices() -> Any:
    """Active staff who can be given work."""
    return get_user_model().objects.filter(is_active=True).order_by("full_name")


class BookingDetailsForm(BootstrapForm):
    """PNR and time limit of a held ticket."""

    pnr = forms.CharField(label=_("PNR"), max_length=20, required=False)
    time_limit = forms.DateTimeField(
        label=_("Ticketing time limit"), required=False, widget=DateTimeInput()
    )


class IssueTicketForm(BootstrapForm):
    """E-ticket number when issuing."""

    ticket_no = forms.CharField(label=_("E-ticket number"), max_length=30)


class SegmentForm(BootstrapForm):
    """One flight."""

    origin = forms.CharField(label=_("From"), max_length=3, min_length=3)
    destination = forms.CharField(label=_("To"), max_length=3, min_length=3)
    flight_no = forms.CharField(label=_("Flight"), max_length=12)
    departs_at = forms.DateTimeField(label=_("Departs"), widget=DateTimeInput())
    arrives_at = forms.DateTimeField(label=_("Arrives"), required=False, widget=DateTimeInput())


class CaseDetailsForm(BootstrapModelForm):
    """Assignment, appointment and references."""

    class Meta:
        model = ServiceCase
        fields = ["assigned_to", "travel_date", "submit_at", "appointment_at", "reference"]
        widgets = {"travel_date": DateInput(), "appointment_at": DateTimeInput()}
        labels = {"assigned_to": _("Handled by"), "submit_at": _("Submit at")}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["assigned_to"].queryset = staff_choices()  # type: ignore[attr-defined]


class DocumentUploadForm(BootstrapForm):
    """Customer's copy of a checklist document."""

    file = forms.FileField(
        label=_("File (PDF, JPEG or PNG)"),
        validators=[validate_document],
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,application/pdf"}),
    )


class AddDocumentForm(BootstrapForm):
    """Extra checklist line."""

    name = forms.CharField(label=_("Document"), max_length=120)
    rule = forms.CharField(label=_("Requirement"), max_length=255, required=False)
    is_mandatory = forms.BooleanField(label=_("Mandatory"), required=False, initial=True)


class TaskForm(BootstrapForm):
    """New task."""

    title = forms.CharField(label=_("Task"), max_length=200)
    due_at = forms.DateTimeField(label=_("Due"), widget=DateTimeInput())
    assigned_to = forms.ModelChoiceField(
        label=_("Assign to"), queryset=get_user_model().objects.none()
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["assigned_to"].queryset = staff_choices()  # type: ignore[attr-defined]


class ChecklistTemplateForm(BootstrapModelForm):
    """Template with its documents as lines: `Name | requirement`, optional ones start with `?`."""

    items = forms.CharField(
        label=_("Documents"),
        widget=forms.Textarea(attrs={"rows": 10}),
        help_text=_(
            "One document per line: “Name | requirement”. Start a line with “?” for an optional document."
        ),
    )

    class Meta:
        model = ChecklistTemplate
        fields = ["name", "service_type", "countries", "visa_type", "is_active"]
        widgets = {"countries": forms.SelectMultiple(attrs={"size": 8})}
        labels = {"service_type": _("Service"), "is_active": _("Active")}
        # The model's help texts are not translated, so the form gives its own.
        help_texts = {
            "countries": _(
                "Leave empty for any country. Hold Ctrl (Cmd on a Mac) to pick more than one."
            ),
            "visa_type": _("Only for this visa type. Leave blank for any."),
            "is_active": _("Inactive checklists aren’t offered to new cases."),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        from core.models import Country

        # Active countries, plus any inactive one this checklist already links to.
        current = Country.objects.filter(checklist_templates=self.instance.pk or 0)
        self.fields["countries"].queryset = (  # type: ignore[attr-defined]
            Country.objects.active() | current
        ).distinct()
        if self.instance.pk:
            lines = []
            for item in self.instance.items.all():
                prefix = "" if item.is_mandatory else "?"
                lines.append(f"{prefix}{item.name}" + (f" | {item.rule}" if item.rule else ""))
            self.initial["items"] = "\n".join(lines)

    def clean_items(self) -> list[tuple[str, str, bool]]:
        """Parse the lines."""
        parsed = []
        for raw in self.cleaned_data["items"].splitlines():
            line = raw.strip()
            if not line:
                continue
            mandatory = not line.startswith("?")
            line = line.lstrip("?").strip()
            name, _sep, rule = line.partition("|")
            if name.strip():
                parsed.append((name.strip()[:120], rule.strip()[:255], mandatory))
        if not parsed:
            raise forms.ValidationError(_("Add at least one document."))
        return parsed

    @transaction.atomic
    def save(self, commit: bool = True) -> ChecklistTemplate:
        """Save the template and replace its items (cases keep their own copies)."""
        template = super().save(commit=True)
        template.items.all().delete()
        ChecklistItem.objects.bulk_create(
            ChecklistItem(template=template, position=i, name=n, rule=r, is_mandatory=m)
            for i, (n, r, m) in enumerate(self.cleaned_data["items"], start=1)
        )
        return template
