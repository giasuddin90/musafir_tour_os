"""Sales forms: the single invoice screen (formset), payments, reissue, refund, cancel, payout."""

from __future__ import annotations

from typing import Any

from django import forms
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from core.constants import PaymentMethod, ServiceType
from core.forms import BootstrapForm, BootstrapModelForm, DateInput
from finance.models import MoneyAccount
from sales.constants import CustomerPaymentMethod
from sales.line_details import ALL_FIELDS, LineDetailsForm
from sales.models import ServiceItem
from vendors.models import Vendor


class InvoiceHeaderForm(BootstrapForm):
    """Dates, notes and an optional instalment schedule (up to 3 rows)."""

    issue_date = forms.DateField(label=_("Invoice date"), widget=DateInput())
    due_date = forms.DateField(label=_("Due date"), widget=DateInput())
    notes = forms.CharField(
        label=_("Notes (printed)"), required=False, widget=forms.Textarea(attrs={"rows": 2})
    )
    inst1_date = forms.DateField(label=_("Instalment 1 date"), required=False, widget=DateInput())
    inst1_amount = forms.DecimalField(
        label=_("Instalment 1 amount"), required=False, min_value=0.01, decimal_places=2
    )
    inst2_date = forms.DateField(label=_("Instalment 2 date"), required=False, widget=DateInput())
    inst2_amount = forms.DecimalField(
        label=_("Instalment 2 amount"), required=False, min_value=0.01, decimal_places=2
    )
    inst3_date = forms.DateField(label=_("Instalment 3 date"), required=False, widget=DateInput())
    inst3_amount = forms.DecimalField(
        label=_("Instalment 3 amount"), required=False, min_value=0.01, decimal_places=2
    )

    def instalments(self) -> list[dict[str, Any]]:
        """Filled instalment rows."""
        rows = []
        for i in (1, 2, 3):
            if self.cleaned_data.get(f"inst{i}_date") and self.cleaned_data.get(f"inst{i}_amount"):
                rows.append(
                    {
                        "due_date": self.cleaned_data[f"inst{i}_date"],
                        "amount": self.cleaned_data[f"inst{i}_amount"],
                    }
                )
        return rows


class LineForm(LineDetailsForm):
    """One invoice line with its per-type details; cost fields only for `view_cost_price`."""

    id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    service_item = forms.ModelChoiceField(
        label=_("Saved service"),
        queryset=ServiceItem.objects.filter(is_active=True),
        required=False,
        empty_label=_("Pick a saved service (optional)"),
    )
    service_type = forms.ChoiceField(label=_("Type"), choices=ServiceType.choices)
    description = forms.CharField(
        label=_("Description"),
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": _("Description printed on the invoice")}),
    )
    travel_date = forms.DateField(label=_("Travel date"), required=False, widget=DateInput())
    travellers: forms.ModelMultipleChoiceField = forms.ModelMultipleChoiceField(
        label=_("Travellers"), queryset=None, required=False
    )
    quantity = forms.IntegerField(label=_("Qty"), min_value=1, initial=1)
    unit_price = forms.DecimalField(
        label=_("Unit price (৳)"), min_value=0, decimal_places=2, required=False
    )
    discount = forms.DecimalField(
        label=_("Discount (৳)"), min_value=0, decimal_places=2, initial=0, required=False
    )
    vendor = forms.ModelChoiceField(
        label=_("Vendor"),
        queryset=Vendor.objects.filter(is_active=True),
        required=False,
        empty_label=_("No vendor: direct service"),
    )
    vendor_cost = forms.DecimalField(
        label=_("Vendor cost (৳)"), min_value=0, decimal_places=2, required=False
    )
    vendor_reference = forms.CharField(label=_("Vendor reference"), required=False, max_length=60)

    def __init__(
        self, *args: Any, customer: Any = None, show_cost: bool = False, **kwargs: Any
    ) -> None:
        super().__init__(*args, **kwargs)
        self.fields["travellers"].queryset = (  # type: ignore[attr-defined]
            customer.travellers.all() if customer else ServiceItem.objects.none()
        )
        self.fields["travellers"].widget.attrs["class"] = "form-select"
        if not show_cost:
            self.fields.pop("vendor_cost")
        for name in ("service_item", "service_type", "vendor"):
            self.fields[name].widget.attrs["class"] = "form-select"

    def clean(self) -> dict[str, Any]:
        """Fill blanks from the picked service; the discount cannot exceed the price."""
        data = super().clean() or {}
        self._fill_from_service(data)
        self._check_details(data)
        if data.get("unit_price") is not None and data.get("quantity"):
            if (data.get("discount") or 0) > data["unit_price"] * data["quantity"]:
                self.add_error("discount", _("The discount is more than the price."))
        return data

    def _check_details(self, data: dict[str, Any]) -> None:
        """Put each missing or wrong detail (country, hotel…) beside its own box."""
        from sales.line_details import validate_details

        if not data.get("service_type"):
            return
        for name, message in validate_details(data["service_type"], data)[3].items():
            if name in self.fields and name not in self.errors:
                self.add_error(name, message)

    def _fill_from_service(self, data: dict[str, Any]) -> None:
        """A blank price means "use the service's defaults": its price and its vendor.

        The page script fills these in as soon as a service is picked; this does the same when
        the form is sent without JavaScript. The vendor is only filled together with the price,
        so a typed price with a cleared vendor stays a direct service.
        """
        item = data.get("service_item")
        if item and not data.get("description"):
            data["description"] = item.name
        if not data.get("description") and "description" not in self.errors:
            self.add_error("description", _("Enter a description."))
        if data.get("unit_price") is not None or "unit_price" in self.errors:
            return
        if item is None:
            self.add_error("unit_price", _("Enter a price."))
        elif item.default_price is None:
            self.add_error("unit_price", _("Enter a price; this service has no default price."))
        else:
            data["unit_price"] = item.default_price
            vendor = item.default_vendor
            if not data.get("vendor") and vendor is not None and vendor.is_active:
                data["vendor"] = vendor

    def line_data(self) -> dict[str, Any]:
        """Data for `sales.services.save_draft`."""
        d = self.cleaned_data
        return {
            "id": d.get("id"),
            "service_item": d.get("service_item"),
            "service_type": d["service_type"],
            "description": d["description"],
            "travel_date": d.get("travel_date"),
            "travellers": list(d.get("travellers") or []),
            "quantity": d["quantity"],
            "unit_price": d["unit_price"],
            "discount": d.get("discount") or 0,
            "vendor": d.get("vendor"),
            "vendor_cost": d.get("vendor_cost"),
            "vendor_reference": d.get("vendor_reference", ""),
            "details_raw": {k: d.get(k) for k in ALL_FIELDS + ["pnr", "ticket_no"]},
        }


class BaseLineFormSet(forms.BaseFormSet):
    """Lines formset passing the customer and cost visibility to each form."""

    def __init__(
        self, *args: Any, customer: Any = None, show_cost: bool = False, **kwargs: Any
    ) -> None:
        self.customer = customer
        self.show_cost = show_cost
        super().__init__(*args, **kwargs)

    def get_form_kwargs(self, index: int | None) -> dict[str, Any]:
        """Per-form kwargs."""
        return {"customer": self.customer, "show_cost": self.show_cost}


LineFormSet = forms.formset_factory(
    LineForm, formset=BaseLineFormSet, extra=0, min_num=1, validate_min=True, can_delete=True
)


class PaymentPanelForm(BootstrapForm):
    """Inline payment for "Save and receive payment"."""

    pay_amount = forms.DecimalField(
        label=_("Amount received (৳)"), required=False, min_value=0.01, decimal_places=2
    )
    pay_method = forms.ChoiceField(label=_("Method"), choices=PaymentMethod.choices, required=False)
    pay_account = forms.ModelChoiceField(
        label=_("Received into"),
        queryset=MoneyAccount.objects.filter(is_active=True),
        required=False,
        empty_label=_("Choose an account"),
    )
    pay_reference = forms.CharField(label=_("Reference / transaction ID"), required=False)


class SendForm(BootstrapForm):
    """Channels for "Save and send"."""

    send_whatsapp = forms.BooleanField(label=_("WhatsApp"), required=False, initial=True)
    send_sms = forms.BooleanField(label=_("SMS"), required=False)
    send_email = forms.BooleanField(label=_("Email"), required=False)

    def channels(self) -> list[str]:
        """Chosen channels."""
        d = self.cleaned_data if hasattr(self, "cleaned_data") else {}
        return [
            c
            for c, key in (
                ("WHATSAPP", "send_whatsapp"),
                ("SMS", "send_sms"),
                ("EMAIL", "send_email"),
            )
            if d.get(key)
        ]


class PaymentForm(BootstrapForm):
    """Record a payment received (allocations are separate fields per invoice)."""

    amount = forms.DecimalField(label=_("Amount (৳)"), min_value=0.01, decimal_places=2)
    received_on = forms.DateField(label=_("Received on"), widget=DateInput())
    method = forms.ChoiceField(label=_("Method"), choices=CustomerPaymentMethod.choices)
    receiving_account = forms.ModelChoiceField(
        label=_("Received into"),
        queryset=MoneyAccount.objects.filter(is_active=True),
        required=False,
        empty_label=_("Choose an account"),
    )
    reference = forms.CharField(label=_("Reference / transaction ID"), required=False)
    confirm_duplicate = forms.BooleanField(
        label=_("Save even though the reference was used before"), required=False
    )


class ReissueForm(BootstrapForm):
    """Reissue a line (R16)."""

    vendor_cost = forms.DecimalField(
        label=_("Vendor reissue cost (৳)"), min_value=0, decimal_places=2, initial=0
    )
    customer_charge = forms.DecimalField(
        label=_("Customer reissue charge (৳)"), min_value=0, decimal_places=2
    )
    new_travel_date = forms.DateField(
        label=_("New travel date"), required=False, widget=DateInput()
    )
    new_pnr = forms.CharField(label=_("New PNR"), required=False)
    new_ticket_no = forms.CharField(label=_("New ticket no."), required=False)
    new_route = forms.CharField(label=_("New route"), required=False)
    reason = forms.CharField(label=_("Reason"), max_length=255)


class RefundForm(BootstrapForm):
    """Request a refund on a line (R15)."""

    vendor_refund_amount = forms.DecimalField(
        label=_("Vendor will return (৳)"), min_value=0, decimal_places=2, initial=0
    )
    refund_charge = forms.DecimalField(
        label=_("Refund charge Musafir keeps (৳)"), min_value=0, decimal_places=2, initial=0
    )
    reason = forms.CharField(label=_("Reason"), max_length=255)


class CancelForm(BootstrapForm):
    """Cancel reason (charges per line are separate fields)."""

    reason = forms.CharField(label=_("Reason"), widget=forms.Textarea(attrs={"rows": 2}))


class VendorCostForm(BootstrapForm):
    """Fill in or correct a vendor cost."""

    vendor = forms.ModelChoiceField(
        label=_("Vendor"), queryset=Vendor.objects.filter(is_active=True)
    )
    vendor_cost = forms.DecimalField(label=_("Vendor cost (৳)"), min_value=0, decimal_places=2)
    vendor_reference = forms.CharField(label=_("Vendor reference"), required=False)
    vendor_cost_due_date = forms.DateField(
        label=_("Due to vendor on"), required=False, widget=DateInput()
    )


class PayoutForm(BootstrapForm):
    """Pay customer credit back."""

    amount = forms.DecimalField(label=_("Amount (৳)"), min_value=0.01, decimal_places=2)
    paid_on = forms.DateField(label=_("Paid on"), widget=DateInput())
    method = forms.ChoiceField(label=_("Method"), choices=PaymentMethod.choices)
    paying_account = forms.ModelChoiceField(
        label=_("Paid from"),
        queryset=MoneyAccount.objects.filter(is_active=True),
        empty_label=_("Choose an account"),
    )
    reference = forms.CharField(label=_("Reference"), required=False)


class RejectForm(BootstrapForm):
    """Reject a refund."""

    reason = forms.CharField(label=_("Reason"), required=False)


class ServiceItemForm(BootstrapModelForm):
    """A service on the invoice line picker: name, type, defaults, order and status."""

    class Meta:
        model = ServiceItem
        fields = [
            "name",
            "service_type",
            "default_price",
            "default_vendor",
            "sort_order",
            "is_active",
        ]
        labels = {
            "name": _("Service name"),
            "service_type": _("Service type"),
            "default_price": _("Default price (৳)"),
            "sort_order": _("Order in the picker"),
            "is_active": _("Active: staff can pick it on new invoice lines"),
        }
        help_texts = {
            "name": _("As staff look for it, e.g. Umrah package 14 nights."),
            "default_price": _(
                "Leave blank when the price changes every time, such as air tickets."
            ),
            "default_vendor": _("Leave blank for a service Musafir provides itself."),
            "sort_order": _("Lower numbers show first."),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Offer active vendors and a placeholder that says what a blank price means."""
        super().__init__(*args, **kwargs)
        # Active vendors only, plus the one already saved so an edit doesn't silently drop it.
        current = self.instance.default_vendor_id
        vendors = Vendor.objects.filter(is_active=True)
        if current:
            vendors = Vendor.objects.filter(Q(is_active=True) | Q(pk=current))
        vendor_field = self.fields["default_vendor"]
        assert isinstance(vendor_field, forms.ModelChoiceField)
        vendor_field.queryset = vendors.order_by("name")
        vendor_field.empty_label = _("No default vendor")
        self.fields["default_price"].widget.attrs.update(
            {"inputmode": "decimal", "placeholder": _("No default price")}
        )

    def clean_name(self) -> str:
        """No two live services share a name; the database constraint can't be checked by the
        form because it depends on `deleted_at`, which isn't a form field."""
        name: str = self.cleaned_data["name"]
        taken = ServiceItem.objects.filter(name=name).exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError(_("A service with this name already exists."))
        return name
