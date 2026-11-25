"""Customer models (data-model.md customers)."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import Q

from audit.mixins import AuditedModel
from core.constants import Module
from core.models import SoftDeleteModel, TimeStampedModel, UUIDModel
from core.querysets import SoftDeleteManager, SoftDeleteQuerySet
from core.validators import UUIDUploadTo, validate_document
from customers.constants import (
    BalanceDirection,
    ConsentChannel,
    ConsentSource,
    ConsentStatus,
    CustomerType,
    DocType,
    DuplicateStatus,
    Gender,
    MatchedOn,
    Relation,
)
from customers.normalise import normalise_email, normalise_id, normalise_phone


class CustomerQuerySet(SoftDeleteQuerySet):
    """Customers filtered by the CUSTOMERS data level."""

    scope_module = Module.CUSTOMERS


class Customer(UUIDModel, SoftDeleteModel, AuditedModel):
    """An individual, family group or company that buys services."""

    customer_type = models.CharField(
        max_length=12, choices=CustomerType.choices, default=CustomerType.INDIVIDUAL
    )
    name = models.CharField(max_length=150)
    primary_phone = models.CharField(max_length=20, blank=True, db_index=True)
    email = models.EmailField(blank=True, db_index=True)
    messenger_psid = models.CharField(max_length=64, blank=True, db_index=True)
    whatsapp_id = models.CharField(max_length=32, blank=True, db_index=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=80, blank=True)
    country = models.CharField(max_length=2, blank=True, default="BD")
    date_of_birth = models.DateField(null=True, blank=True)
    anniversary = models.DateField(null=True, blank=True)
    corporate_contact_person = models.CharField(max_length=120, blank=True)
    corporate_billing_email = models.EmailField(blank=True)
    # Null = unassigned contact created from an inbound message (research R25).
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="owned_customers",
    )
    branch = models.ForeignKey("company.Branch", on_delete=models.PROTECT, related_name="customers")
    merged_into = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="merged_customers"
    )
    notes = models.TextField(blank=True)

    objects = SoftDeleteManager.from_queryset(CustomerQuerySet)()  # type: ignore[misc,assignment]

    all_objects = SoftDeleteManager.from_queryset(CustomerQuerySet)(include_deleted=True)  # type: ignore[misc,assignment]  # noqa: E501

    class Meta:
        ordering = ["name"]
        permissions = [
            ("view_identity_documents", "Can view passports, NIDs and identity documents"),
            ("merge_customer", "Can merge duplicate customers"),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Normalise identifiers before saving (matching compares normalised values)."""
        self.primary_phone = normalise_phone(self.primary_phone)
        self.email = normalise_email(self.email)
        super().save(*args, **kwargs)

    @property
    def has_contact(self) -> bool:
        """True when the customer can receive an invoice (phone or email)."""
        return bool(self.primary_phone or self.email or self.whatsapp_id)


class Traveller(SoftDeleteModel, AuditedModel):
    """A person who travels on a customer's bookings."""

    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="travellers")
    full_name = models.CharField(max_length=150, help_text="As in the passport.")
    gender = models.CharField(max_length=1, choices=Gender.choices, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    passport_number = models.CharField(max_length=20, blank=True, db_index=True)
    passport_issue_date = models.DateField(null=True, blank=True)
    passport_expiry_date = models.DateField(null=True, blank=True, db_index=True)
    nationality = models.CharField(max_length=2, blank=True, default="BD")
    nid_number = models.CharField(max_length=20, blank=True, db_index=True)
    relation = models.CharField(max_length=10, choices=Relation.choices, default=Relation.SELF)

    class Meta:
        ordering = ["full_name"]

    def __str__(self) -> str:
        return self.full_name

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Normalise identity numbers."""
        self.passport_number = normalise_id(self.passport_number)
        self.nid_number = normalise_id(self.nid_number)
        super().save(*args, **kwargs)


class CustomerDocument(UUIDModel, SoftDeleteModel, AuditedModel):
    """A private file in the customer's document vault (FR-027). Not encrypted; never public."""

    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="documents")
    traveller = models.ForeignKey(
        Traveller, null=True, blank=True, on_delete=models.PROTECT, related_name="documents"
    )
    doc_type = models.CharField(max_length=20, choices=DocType.choices)
    file = models.FileField(upload_to=UUIDUploadTo("documents"), validators=[validate_document])
    original_name = models.CharField(max_length=255, blank=True)
    content_type = models.CharField(max_length=60, blank=True)
    size_bytes = models.PositiveIntegerField(default=0)
    expiry_date = models.DateField(null=True, blank=True, db_index=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="uploaded_documents"
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.get_doc_type_display()} – {self.customer}"


class Consent(TimeStampedModel, AuditedModel):
    """Consent history per channel; the latest row wins (FR-008)."""

    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="consents")
    channel = models.CharField(max_length=10, choices=ConsentChannel.choices)
    status = models.CharField(max_length=10, choices=ConsentStatus.choices)
    source = models.CharField(max_length=20, choices=ConsentSource.choices)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="recorded_consents",
    )

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.customer}: {self.channel} {self.status}"


class DuplicateFlag(TimeStampedModel, AuditedModel):
    """A possible duplicate for staff to resolve; never merged automatically (FR-018)."""

    customer_a = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="duplicate_flags_a"
    )
    customer_b = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="duplicate_flags_b"
    )
    matched_on = models.CharField(max_length=10, choices=MatchedOn.choices)
    status = models.CharField(
        max_length=15, choices=DuplicateStatus.choices, default=DuplicateStatus.OPEN, db_index=True
    )
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="resolved_duplicates",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer_a", "customer_b", "matched_on"],
                condition=Q(status=DuplicateStatus.OPEN),
                name="customers_duplicateflag_open_once",
            ),
            models.CheckConstraint(
                condition=~Q(customer_a=models.F("customer_b")),
                name="customers_duplicateflag_two_customers",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.customer_a} ~ {self.customer_b} ({self.matched_on})"


class CustomerOpeningBalance(UUIDModel, AuditedModel):
    """An old due entered when the customer is added; first row of the customer ledger."""

    customer = models.OneToOneField(
        Customer, on_delete=models.PROTECT, related_name="opening_balance"
    )
    direction = models.CharField(max_length=15, choices=BalanceDirection.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    as_of_date = models.DateField()
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="customer_opening_balances"
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="customers_customeropeningbalance_amount_positive"
            )
        ]

    def __str__(self) -> str:
        return f"Opening balance {self.customer}: {self.amount}"


__all__ = [
    "Customer",
    "Traveller",
    "CustomerDocument",
    "Consent",
    "DuplicateFlag",
    "CustomerOpeningBalance",
    "ConsentChannel",
    "ConsentSource",
    "ConsentStatus",
]
