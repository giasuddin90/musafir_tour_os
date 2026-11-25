"""Reissues and refunds recorded on an invoice line (research R15, R16)."""

from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q

from audit.mixins import AuditedModel
from core.models import UUIDModel
from sales.constants import CustomerSettlement, RefundStatus, VendorRefundStatus


class LineReissue(UUIDModel, AuditedModel):
    """A date/route change: vendor cost to the vendor ledger, customer charge to the invoice."""

    line = models.ForeignKey("sales.InvoiceLine", on_delete=models.PROTECT, related_name="reissues")
    reissued_on = models.DateField()
    # Snapshots of the line details before and after; display only.
    old_details = models.JSONField(default=dict)
    new_details = models.JSONField(default=dict)
    new_travel_date = models.DateField(null=True, blank=True)
    vendor_cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    customer_charge = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    # Snapshot: VAT on the charge at the invoice's VAT rate, rounded once.
    vat_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    reason = models.CharField(max_length=255)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="line_reissues"
    )

    class Meta:
        ordering = ["reissued_on", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(vendor_cost__gte=0), name="sales_linereissue_cost_not_negative"
            ),
            models.CheckConstraint(
                condition=Q(customer_charge__gte=0), name="sales_linereissue_charge_not_negative"
            ),
            models.CheckConstraint(
                condition=Q(vat_amount__gte=0), name="sales_linereissue_vat_not_negative"
            ),
        ]

    def __str__(self) -> str:
        return f"Reissue {self.reissued_on} · {self.line}"


class LineRefund(UUIDModel, AuditedModel):
    """A refund on a line; amounts are snapshotted at approval (R15)."""

    line = models.ForeignKey("sales.InvoiceLine", on_delete=models.PROTECT, related_name="refunds")
    status = models.CharField(
        max_length=10, choices=RefundStatus.choices, default=RefundStatus.REQUESTED, db_index=True
    )
    reason = models.CharField(max_length=255)
    refund_charge = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    vendor_refund_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0")
    )
    # Snapshots at approval: later payments change apportionment, the approved refund must not change.
    revenue_reversed = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    vat_reversed = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    paid_for_line = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    customer_refund_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0")
    )
    customer_settlement = models.CharField(
        max_length=15, choices=CustomerSettlement.choices, default=CustomerSettlement.PENDING
    )
    vendor_refund_status = models.CharField(
        max_length=15,
        choices=VendorRefundStatus.choices,
        default=VendorRefundStatus.NOT_APPLICABLE,
        db_index=True,
    )
    vendor_refund_settled_on = models.DateField(null=True, blank=True)
    vendor_refund_method = models.CharField(max_length=15, blank=True)
    vendor_refund_account = models.ForeignKey(
        "finance.MoneyAccount",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="vendor_refunds",
    )
    vendor_refund_reference = models.CharField(max_length=60, blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="requested_refunds"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="approved_refunds",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [
            ("request_refund", "Can request refunds on invoice lines"),
            ("approve_refund", "Can approve or reject refunds"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["line"],
                condition=~Q(status=RefundStatus.REJECTED),
                name="sales_linerefund_one_open_per_line",
            ),
            models.CheckConstraint(
                condition=Q(refund_charge__gte=0), name="sales_linerefund_charge_not_negative"
            ),
            models.CheckConstraint(
                condition=Q(vendor_refund_amount__gte=0),
                name="sales_linerefund_vendor_amount_not_negative",
            ),
            models.CheckConstraint(
                condition=Q(customer_refund_amount__gte=0),
                name="sales_linerefund_customer_amount_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"Refund {self.get_status_display()} · {self.line}"
