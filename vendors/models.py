"""Vendor models (data-model.md vendors)."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from audit.mixins import AuditedModel
from core.constants import PaymentMethod
from core.models import SoftDeleteModel, TimeStampedModel, UUIDModel
from core.querysets import SoftDeleteManager, SoftDeleteQuerySet
from vendors.constants import VendorBalanceDirection, VendorType


class VendorQuerySet(SoftDeleteQuerySet):
    """Vendors are company-wide records (no owner)."""

    def active(self) -> VendorQuerySet:
        """Vendors that can be picked on new lines."""
        return self.filter(is_active=True)


class Vendor(UUIDModel, SoftDeleteModel, AuditedModel):
    """A supplier of vendor services (airline, consolidator, hotel …)."""

    name = models.CharField(max_length=150)
    vendor_type = models.CharField(max_length=20, choices=VendorType.choices)
    contact_person = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    default_payment_days = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    objects = SoftDeleteManager.from_queryset(VendorQuerySet)()  # type: ignore[misc,assignment]

    all_objects = SoftDeleteManager.from_queryset(VendorQuerySet)(include_deleted=True)  # type: ignore[misc,assignment]

    class Meta:
        ordering = ["name"]
        permissions = [("settle_vendor_refund", "Can mark vendor refunds received or adjusted")]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "vendor_type",
                condition=Q(deleted_at__isnull=True),
                name="vendors_vendor_name_type_ci_unique",
            )
        ]

    def __str__(self) -> str:
        return self.name


class VendorOpeningBalance(UUIDModel, AuditedModel):
    """An old due entered when the vendor is added; first row of the vendor ledger (FR-032a)."""

    vendor = models.OneToOneField(Vendor, on_delete=models.PROTECT, related_name="opening_balance")
    direction = models.CharField(max_length=15, choices=VendorBalanceDirection.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    as_of_date = models.DateField()
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="vendor_opening_balances"
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="vendors_vendoropeningbalance_amount_positive"
            )
        ]

    def __str__(self) -> str:
        return f"Opening balance {self.vendor}: {self.amount}"


class VendorPayment(UUIDModel, AuditedModel):
    """Money paid to a vendor (never deleted, FR-007)."""

    number = models.CharField(max_length=30, unique=True)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_on = models.DateField(db_index=True)
    method = models.CharField(max_length=16, choices=PaymentMethod.choices)
    paying_account = models.ForeignKey(
        "finance.MoneyAccount", on_delete=models.PROTECT, related_name="vendor_payments"
    )
    reference = models.CharField(max_length=80, blank=True, db_index=True)
    branch = models.ForeignKey(
        "company.Branch", on_delete=models.PROTECT, related_name="vendor_payments"
    )
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="vendor_payments"
    )
    note = models.TextField(blank=True)

    class Meta:
        ordering = ["-paid_on", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="vendors_vendorpayment_amount_positive"
            )
        ]

    def __str__(self) -> str:
        return self.number

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        """Vendor payments are never removed."""
        raise PermissionError("Vendor payments are never deleted.")


class VendorPaymentAllocation(TimeStampedModel):
    """Optional link of part of a vendor payment to an invoice line."""

    payment = models.ForeignKey(VendorPayment, on_delete=models.CASCADE, related_name="allocations")
    invoice_line = models.ForeignKey(
        "sales.InvoiceLine", on_delete=models.PROTECT, related_name="vendor_allocations"
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="vendors_vendorpaymentallocation_amount_positive"
            )
        ]
