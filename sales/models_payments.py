"""Customer payments, allocations and refund payouts (data-model.md sales)."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from audit.mixins import AuditedModel
from core.constants import Module, PaymentMethod
from core.models import TimeStampedModel, UUIDModel
from core.querysets import ScopedQuerySet
from sales.constants import CustomerPaymentMethod


class PaymentQuerySet(ScopedQuerySet):
    """Payments scoped like sales (owner = who received it)."""

    scope_module = Module.SALES
    owner_lookup = "received_by"


class Payment(UUIDModel, AuditedModel):
    """Money received from a customer (never deleted, FR-007). `number` is the receipt number."""

    number = models.CharField(max_length=30, unique=True)
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.PROTECT, related_name="payments"
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    received_on = models.DateField(db_index=True)
    method = models.CharField(max_length=16, choices=CustomerPaymentMethod.choices)
    receiving_account = models.ForeignKey(
        "finance.MoneyAccount",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="customer_payments",
    )
    reference = models.CharField(max_length=80, blank=True, db_index=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="received_payments"
    )
    branch = models.ForeignKey("company.Branch", on_delete=models.PROTECT, related_name="payments")
    share_token_issued_at = models.DateTimeField(null=True, blank=True)

    objects = PaymentQuerySet.as_manager()

    class Meta:
        ordering = ["-received_on", "-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="sales_payment_amount_positive"),
            models.CheckConstraint(
                condition=Q(method=CustomerPaymentMethod.CUSTOMER_CREDIT)
                | Q(receiving_account__isnull=False),
                name="sales_payment_account_required",
            ),
        ]

    def __str__(self) -> str:
        return self.number

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        """Posted payments are never removed (FR-007)."""
        raise PermissionError("Payments are never deleted.")


class PaymentAllocation(TimeStampedModel):
    """Part of a payment applied to one invoice or to the opening balance."""

    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="allocations")
    invoice = models.ForeignKey(
        "sales.Invoice", null=True, blank=True, on_delete=models.PROTECT, related_name="allocations"
    )
    opening_balance = models.ForeignKey(
        "customers.CustomerOpeningBalance",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="allocations",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="sales_paymentallocation_amount_positive"
            ),
            models.CheckConstraint(
                condition=(Q(invoice__isnull=False) & Q(opening_balance__isnull=True))
                | (Q(invoice__isnull=True) & Q(opening_balance__isnull=False)),
                name="sales_paymentallocation_one_target",
            ),
        ]


class CustomerRefundPayout(UUIDModel, AuditedModel):
    """Money paid back to a customer; `number` is the refund note (never deleted)."""

    number = models.CharField(max_length=30, unique=True)
    refund = models.ForeignKey(
        "sales.LineRefund", null=True, blank=True, on_delete=models.PROTECT, related_name="payouts"
    )
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.PROTECT, related_name="refund_payouts"
    )
    # The branch that numbered the refund note and paid it out; printed in its header.
    branch = models.ForeignKey(
        "company.Branch", on_delete=models.PROTECT, related_name="refund_payouts"
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_on = models.DateField()
    method = models.CharField(max_length=16, choices=PaymentMethod.choices)
    paying_account = models.ForeignKey(
        "finance.MoneyAccount", on_delete=models.PROTECT, related_name="refund_payouts"
    )
    reference = models.CharField(max_length=80, blank=True)
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="refund_payouts"
    )
    share_token_issued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-paid_on", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="sales_customerrefundpayout_amount_positive"
            )
        ]

    def __str__(self) -> str:
        return self.number

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        """Refund payouts are never removed."""
        raise PermissionError("Refund payouts are never deleted.")
