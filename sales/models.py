"""Sales models (data-model.md sales): service list, invoices and lines, instalments.

Reissues/refunds live in `models_changes.py`, payments in `models_payments.py`; all are re-exported here.
Totals, balances and statuses are derived (`with_totals()`, `with_amounts()`, `totals`), never stored.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from audit.mixins import AuditedModel
from core.constants import Module, ServiceType
from core.models import SoftDeleteModel, TimeStampedModel, UUIDModel
from core.querysets import SoftDeleteManager, SoftDeleteQuerySet
from sales.constants import InvoiceState


class ServiceItem(SoftDeleteModel, AuditedModel):
    """The service list: pick a line in one or two clicks. Deleted only while unused (soft)."""

    name = models.CharField(max_length=120)
    service_type = models.CharField(max_length=12, choices=ServiceType.choices)
    default_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    default_vendor = models.ForeignKey(
        "vendors.Vendor",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="default_for_services",
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(default_price__isnull=True) | Q(default_price__gte=0),
                name="sales_serviceitem_price_not_negative",
            ),
            # A deleted service frees its name for a new one.
            models.UniqueConstraint(
                fields=["name"],
                condition=Q(deleted_at__isnull=True),
                name="sales_serviceitem_name_unique",
                violation_error_message=_("A service with this name already exists."),
            ),
        ]

    def __str__(self) -> str:
        return self.name


class InvoiceQuerySet(SoftDeleteQuerySet):
    """Invoices filtered by the SALES data level, with derived totals on demand."""

    scope_module = Module.SALES

    def with_totals(self) -> InvoiceQuerySet:
        """Annotate subtotal … balance_due, status and is_overdue (research R14)."""
        from sales.querysets import annotate_invoice_totals

        return annotate_invoice_totals(self)  # type: ignore[no-any-return]

    def confirmed(self) -> InvoiceQuerySet:
        """Confirmed invoices."""
        return self.filter(state=InvoiceState.CONFIRMED)


class Invoice(UUIDModel, SoftDeleteModel, AuditedModel):
    """One invoice per booking. Only DRAFT invoices are edited or deleted."""

    number = models.CharField(max_length=30, blank=True)
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.PROTECT, related_name="invoices"
    )
    lead = models.ForeignKey(
        "crm.Lead", null=True, blank=True, on_delete=models.PROTECT, related_name="invoices"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_invoices"
    )
    issue_date = models.DateField()
    due_date = models.DateField()
    state = models.CharField(
        max_length=10, choices=InvoiceState.choices, default=InvoiceState.DRAFT, db_index=True
    )
    # Snapshot of company VAT setting at confirmation (FR-014a).
    vat_applies = models.BooleanField(default=False)
    # Snapshot of the VAT rate at confirmation.
    vat_rate_snapshot = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="cancelled_invoices",
    )
    cancel_reason = models.TextField(blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="confirmed_invoices",
    )
    share_token_issued_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    objects = SoftDeleteManager.from_queryset(InvoiceQuerySet)()  # type: ignore[misc,assignment]

    all_objects = SoftDeleteManager.from_queryset(InvoiceQuerySet)(include_deleted=True)  # type: ignore[misc,assignment]  # noqa: E501

    class Meta:
        ordering = ["-issue_date", "-created_at"]
        permissions = [
            ("view_cost_price", "Can see vendor, vendor cost and profit"),
            ("approve_discount", "Can give discounts above the role limit"),
            ("cancel_invoice", "Can cancel confirmed invoices with nothing paid"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["number"], condition=~Q(number=""), name="sales_invoice_number_unique"
            ),
            models.CheckConstraint(
                condition=Q(due_date__gte=models.F("issue_date")),
                name="sales_invoice_due_after_issue",
            ),
            models.CheckConstraint(
                condition=~Q(state=InvoiceState.CONFIRMED) | ~Q(number=""),
                name="sales_invoice_confirmed_has_number",
            ),
        ]

    def __str__(self) -> str:
        return self.number or f"Draft {str(self.pk)[:8]}"

    @property
    def totals(self) -> Any:
        """Derived figures for this invoice (same values as `with_totals()`)."""
        from sales.amounts import invoice_totals

        return invoice_totals(self)

    @property
    def is_draft(self) -> bool:
        """True while being prepared."""
        return self.state == InvoiceState.DRAFT


class InvoiceLineQuerySet(models.QuerySet):
    """Lines with derived amounts on demand."""

    def with_amounts(self) -> InvoiceLineQuerySet:
        """Annotate line_total, current_total, current_vendor_cost, profit and status."""
        from sales.querysets import annotate_line_amounts

        return annotate_line_amounts(self)  # type: ignore[no-any-return]


class InvoiceLine(TimeStampedModel, AuditedModel):
    """One service sold: direct (no vendor) or vendor service (vendor + cost)."""

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    position = models.PositiveIntegerField(default=0)
    service_item = models.ForeignKey(
        ServiceItem, null=True, blank=True, on_delete=models.PROTECT, related_name="lines"
    )
    # Snapshot of the service item's type (the item may change later).
    service_type = models.CharField(max_length=12, choices=ServiceType.choices)
    description = models.CharField(max_length=255)
    pnr = models.CharField(max_length=20, blank=True, db_index=True)
    ticket_no = models.CharField(max_length=30, blank=True, db_index=True)
    details = models.JSONField(default=dict, blank=True)
    travellers = models.ManyToManyField(
        "customers.Traveller", blank=True, related_name="invoice_lines"
    )
    travel_date = models.DateField(null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    # Snapshot of the agreed price (the service list default may change).
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    # Snapshot: VAT on this line at confirmation, rounded once in Python.
    vat_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    vendor = models.ForeignKey(
        "vendors.Vendor",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="invoice_lines",
    )
    vendor_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    vendor_reference = models.CharField(max_length=60, blank=True)
    vendor_cost_due_date = models.DateField(null=True, blank=True)
    vendor_cancellation_charge = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )

    objects = InvoiceLineQuerySet.as_manager()

    class Meta:
        ordering = ["invoice", "position", "id"]
        permissions = [("reissue_invoiceline", "Can reissue invoice lines")]
        indexes = [
            models.Index(fields=["service_type", "travel_date"], name="sales_line_type_travel_idx")
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="sales_invoiceline_quantity_positive"
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0), name="sales_invoiceline_price_not_negative"
            ),
            models.CheckConstraint(
                condition=Q(discount__gte=0), name="sales_invoiceline_discount_not_negative"
            ),
            models.CheckConstraint(
                condition=Q(discount__lte=models.F("quantity") * models.F("unit_price")),
                name="sales_invoiceline_discount_within_price",
            ),
            models.CheckConstraint(
                condition=Q(vat_amount__gte=0), name="sales_invoiceline_vat_not_negative"
            ),
            models.CheckConstraint(
                condition=Q(vendor_cost__isnull=True) | Q(vendor_cost__gte=0),
                name="sales_invoiceline_cost_not_negative",
            ),
            models.CheckConstraint(
                condition=Q(vendor_cancellation_charge__isnull=True)
                | Q(vendor_cancellation_charge__gte=0),
                name="sales_invoiceline_cancel_charge_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.invoice} · {self.description}"

    @property
    def amounts(self) -> Any:
        """Derived amounts for this line."""
        from sales.amounts import line_amounts

        return line_amounts(self)

    @property
    def vendor_cost_missing(self) -> bool:
        """A vendor service whose cost is not entered yet."""
        return self.vendor_id is not None and self.vendor_cost is None


class Instalment(TimeStampedModel):
    """Optional instalment schedule; status derived from settled amounts oldest-first."""

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="instalments")
    due_date = models.DateField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["due_date", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="sales_instalment_amount_positive"
            )
        ]


from sales.models_changes import LineRefund, LineReissue  # noqa: E402
from sales.models_payments import CustomerRefundPayout, Payment, PaymentAllocation  # noqa: E402

__all__ = [
    "ServiceItem",
    "Invoice",
    "InvoiceLine",
    "Instalment",
    "LineReissue",
    "LineRefund",
    "Payment",
    "PaymentAllocation",
    "CustomerRefundPayout",
]
