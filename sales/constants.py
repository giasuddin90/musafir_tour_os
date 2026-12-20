"""Sales choices (research R14–R18)."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class InvoiceState(models.TextChoices):
    """The only stored lifecycle fact; the displayed status is derived."""

    DRAFT = "DRAFT", _("Draft")
    CONFIRMED = "CONFIRMED", _("Confirmed")
    CANCELLED = "CANCELLED", _("Cancelled")


class InvoiceStatus(models.TextChoices):
    """Derived invoice status (research R14)."""

    DRAFT = "DRAFT", _("Draft")
    UNPAID = "UNPAID", _("Unpaid")
    PARTIALLY_PAID = "PARTIALLY_PAID", _("Partially paid")
    PAID = "PAID", _("Paid")
    CANCELLED = "CANCELLED", _("Cancelled")
    REFUNDED = "REFUNDED", _("Refunded")


class LineStatus(models.TextChoices):
    """Derived line (service) status (FR-040)."""

    DRAFT = "DRAFT", _("Draft")
    CONFIRMED = "CONFIRMED", _("Confirmed")
    REISSUED = "REISSUED", _("Reissued")
    REFUND_PENDING = "REFUND_PENDING", _("Refund pending")
    REFUNDED = "REFUNDED", _("Refunded")
    CANCELLED = "CANCELLED", _("Cancelled")


class RefundStatus(models.TextChoices):
    """Refund approval."""

    REQUESTED = "REQUESTED", _("Requested")
    APPROVED = "APPROVED", _("Approved")
    REJECTED = "REJECTED", _("Rejected")


class CustomerSettlement(models.TextChoices):
    """Customer side of an approved refund."""

    PENDING = "PENDING", _("Pending")
    PAID_OUT = "PAID_OUT", _("Paid out")
    KEPT_AS_CREDIT = "KEPT_AS_CREDIT", _("Kept as credit")


class VendorRefundStatus(models.TextChoices):
    """Vendor side of a refund."""

    NOT_APPLICABLE = "NOT_APPLICABLE", _("Not applicable")
    PENDING = "PENDING", _("Pending")
    RECEIVED = "RECEIVED", _("Received")
    ADJUSTED = "ADJUSTED", _("Adjusted against balance")


class CustomerPaymentMethod(models.TextChoices):
    """Payment methods for money received (no online payments)."""

    CASH = "CASH", _("Cash")
    BANK_TRANSFER = "BANK_TRANSFER", _("Bank transfer")
    BKASH = "BKASH", _("bKash")
    NAGAD = "NAGAD", _("Nagad")
    CARD = "CARD", _("Card")
    CUSTOMER_CREDIT = "CUSTOMER_CREDIT", _("Customer credit")


# Bootstrap Icons for each way a customer pays (payment list and receipt tiles).
CUSTOMER_METHOD_ICONS: dict[str, str] = {
    CustomerPaymentMethod.CASH: "cash-stack",
    CustomerPaymentMethod.BANK_TRANSFER: "bank",
    CustomerPaymentMethod.BKASH: "phone",
    CustomerPaymentMethod.NAGAD: "phone",
    CustomerPaymentMethod.CARD: "credit-card",
    CustomerPaymentMethod.CUSTOMER_CREDIT: "wallet2",
}


REFERENCE_REQUIRED = {"BANK_TRANSFER", "BKASH", "NAGAD", "CARD"}
