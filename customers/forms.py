"""Customer forms."""

from __future__ import annotations

from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapForm, BootstrapModelForm, DateInput
from core.validators import validate_document
from customers.constants import (
    DOC_TYPE_ICONS,
    EXPIRING_DOC_TYPES,
    BalanceDirection,
    ConsentChannel,
    ConsentStatus,
    DocType,
)
from customers.models import Customer, Traveller


class CustomerForm(BootstrapModelForm):
    """Create or edit a customer."""

    class Meta:
        model = Customer
        fields = [
            "customer_type",
            "name",
            "primary_phone",
            "email",
            "address",
            "city",
            "country",
            "date_of_birth",
            "anniversary",
            "corporate_contact_person",
            "corporate_billing_email",
            "notes",
        ]
        widgets = {
            "date_of_birth": DateInput(),
            "anniversary": DateInput(),
            "address": forms.Textarea(attrs={"rows": 2}),
            "notes": forms.Textarea(attrs={"rows": 2}),
            "primary_phone": forms.TextInput(
                attrs={"inputmode": "tel", "data-duplicate-check": "phone"}
            ),
            "email": forms.EmailInput(attrs={"data-duplicate-check": "email"}),
        }


class NewCustomerForm(CustomerForm):
    """Create a customer with an optional opening balance (FR-026a)."""

    opening_direction = forms.ChoiceField(
        label=_("Opening balance"),
        required=False,
        choices=[("", _("No old due"))] + list(BalanceDirection.choices),
    )
    opening_amount = forms.DecimalField(
        label=_("Amount (৳)"), required=False, min_value=0.01, decimal_places=2
    )
    opening_as_of = forms.DateField(label=_("As of"), required=False, widget=DateInput())
    opening_note = forms.CharField(label=_("Note"), required=False)

    def clean(self) -> dict[str, Any]:
        """Amount and date are needed when a direction is chosen."""
        data = super().clean() or {}
        if data.get("opening_direction"):
            if not data.get("opening_amount"):
                self.add_error("opening_amount", _("Enter the amount."))
            if not data.get("opening_as_of"):
                self.add_error("opening_as_of", _("Enter the as-of date."))
        return data


class TravellerForm(BootstrapModelForm):
    """Traveller details."""

    class Meta:
        model = Traveller
        fields = [
            "full_name",
            "relation",
            "gender",
            "date_of_birth",
            "passport_number",
            "passport_issue_date",
            "passport_expiry_date",
            "nationality",
            "nid_number",
        ]
        widgets = {
            "date_of_birth": DateInput(),
            "passport_issue_date": DateInput(),
            "passport_expiry_date": DateInput(),
        }


class DocumentUploadForm(BootstrapForm):
    """Upload to the vault (PDF/JPEG/PNG ≤ 10 MB)."""

    doc_type = forms.ChoiceField(
        label=_("Type"),
        choices=DocType.choices,
        initial=DocType.PASSPORT,
        widget=forms.RadioSelect,
    )
    file = forms.FileField(
        label=_("File"),
        validators=[validate_document],
        widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.jpg,.jpeg,.png"}),
        help_text=_(
            "PDF, JPEG or PNG up to 10 MB. Files are private and shown only to authorised roles."
        ),
    )
    expiry_date = forms.DateField(
        label=_("Expiry date"),
        required=False,
        widget=DateInput(),
    )

    # Read by static/js/modules/doc-expiry.js to show Expiry date only where it applies.
    expiring_types = " ".join(sorted(EXPIRING_DOC_TYPES))

    def type_options(self) -> list[tuple[str, str, str]]:
        """(value, label, icon) for each type chip."""
        return [
            (value, label, DOC_TYPE_ICONS.get(value, "file-earmark-text"))
            for value, label in DocType.choices
        ]


class DocumentEditForm(DocumentUploadForm):
    """Change a vault document's type and expiry; a new file is optional and replaces the old."""

    def __init__(self, *args: Any, document: Any, **kwargs: Any) -> None:
        """Start from the document's values; name the current file in the help text."""
        kwargs.setdefault(
            "initial", {"doc_type": document.doc_type, "expiry_date": document.expiry_date}
        )
        super().__init__(*args, **kwargs)
        self.fields["file"].required = False
        self.fields["file"].help_text = _(
            "Leave empty to keep %(name)s. A new file must be a PDF, JPEG or PNG up to 10 MB."
        ) % {"name": document.original_name or _("the current file")}


class ConsentForm(BootstrapForm):
    """Grant or withdraw consent per channel."""

    channel = forms.ChoiceField(label=_("Channel"), choices=ConsentChannel.choices)
    status = forms.ChoiceField(label=_("Consent"), choices=ConsentStatus.choices)
