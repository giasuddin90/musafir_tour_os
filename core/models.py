"""Abstract base models, document numbering and staff notifications (data-model.md core)."""

from __future__ import annotations

import uuid
from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from audit.mixins import AuditedModel
from core.constants import DocType, NotificationKind
from core.querysets import SoftDeleteManager, SoftDeleteQuerySet


class TimeStampedModel(models.Model):
    """Every model records when it was created (indexed) and last changed (Constitution V)."""

    created_at = models.DateTimeField(default=timezone.now, db_index=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class UUIDModel(TimeStampedModel):
    """Externally visible records use UUID keys so ids cannot be guessed (Constitution V)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class SoftDeleteModel(TimeStampedModel):
    """Business records are hidden, never removed; `all_objects` still sees them (FR-007)."""

    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True, editable=False)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        editable=False,
    )

    objects = SoftDeleteManager.from_queryset(SoftDeleteQuerySet)()

    all_objects = SoftDeleteManager.from_queryset(SoftDeleteQuerySet)(include_deleted=True)

    class Meta:
        abstract = True

    @property
    def is_deleted(self) -> bool:
        """True once the record has been soft-deleted."""
        return self.deleted_at is not None

    def soft_delete(self, by_user: Any = None) -> None:
        """Hide the record; the audit mixin records a DELETE entry."""
        self.deleted_at = timezone.now()
        self.deleted_by = by_user
        setattr(self, "_audit_action", "DELETE")
        self.save(update_fields=["deleted_at", "deleted_by", "updated_at"])

    def restore(self) -> None:
        """Bring back a soft-deleted record; the audit mixin records a RESTORE entry."""
        self.deleted_at = None
        self.deleted_by = None
        setattr(self, "_audit_action", "RESTORE")
        self.save(update_fields=["deleted_at", "deleted_by", "updated_at"])

    def delete(self, *args: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        """Hard deletes are not allowed for business records; use `soft_delete()`."""
        raise PermissionError("Business records are soft-deleted; call soft_delete().")


class DocumentSequence(TimeStampedModel):
    """Gapless number counter per document type, branch and year."""

    doc_type = models.CharField(max_length=20, choices=DocType.choices)
    branch = models.ForeignKey(
        "company.Branch", on_delete=models.PROTECT, related_name="document_sequences"
    )
    year = models.PositiveIntegerField()
    # Locked with select_for_update() while a number is issued.
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["doc_type", "branch", "year"], name="core_documentsequence_unique"
            )
        ]

    def __str__(self) -> str:
        return f"{self.doc_type} {self.branch_id} {self.year}: {self.last_number}"


class Notification(TimeStampedModel):
    """An in-app alert for one staff member."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    kind = models.CharField(max_length=40, choices=NotificationKind.choices)
    text = models.CharField(max_length=255)
    url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    dedupe_key = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "dedupe_key"],
                condition=Q(is_read=False) & ~Q(dedupe_key=""),
                name="core_notification_once_while_unread",
            )
        ]

    def __str__(self) -> str:
        return self.text


class CountryQuerySet(models.QuerySet["Country"]):
    """Country lookups."""

    def active(self) -> "CountryQuerySet":
        """Countries staff can pick."""
        return self.filter(is_active=True)

    def match(self, text: str) -> "Country | None":
        """The country whose name or ISO code is `text` (case ignored), or None."""
        text = (text or "").strip()
        if not text:
            return None
        return self.filter(Q(name__iexact=text) | Q(code__iexact=text)).first()


class Country(TimeStampedModel, AuditedModel):
    """A country, seeded from ISO 3166; checklists and other lists link to it."""

    name = models.CharField(max_length=80, unique=True)
    # ISO 3166-1 alpha-2. Null only for rows staff or old data added without a code.
    code = models.CharField(max_length=2, unique=True, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    objects = CountryQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "countries"
        constraints = [
            models.CheckConstraint(
                condition=Q(code__isnull=True) | Q(code__regex=r"^[A-Z]{2}$"),
                name="core_country_code_format",
            )
        ]

    def __str__(self) -> str:
        return self.name


__all__ = [
    "TimeStampedModel",
    "UUIDModel",
    "SoftDeleteModel",
    "SoftDeleteQuerySet",
    "DocumentSequence",
    "Notification",
    "Country",
]
