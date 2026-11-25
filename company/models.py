"""Company profile, branches, settings and English message templates (data-model.md company)."""

from __future__ import annotations

import string
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from audit.mixins import AuditedModel
from company.constants import ALLOWED_PLACEHOLDERS, TemplateChannel, TemplateKey
from core.models import SoftDeleteModel, TimeStampedModel
from core.validators import UUIDUploadTo, validate_logo


class SingletonModel(models.Model):
    """A table with exactly one row (pk = 1)."""

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Always save as row 1."""
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> Any:
        """Return the single row, creating it with defaults when missing."""
        obj, _created = cls._default_manager.get_or_create(pk=1)
        return obj


class CompanyProfile(SingletonModel, TimeStampedModel, AuditedModel):
    """Printed on every invoice, receipt and refund note (FR-009)."""

    name = models.CharField(max_length=150, default="Musafir Tours")
    logo = models.FileField(
        upload_to=UUIDUploadTo("company"), blank=True, validators=[validate_logo]
    )
    trade_licence_no = models.CharField(max_length=60, blank=True)
    iata_code = models.CharField(max_length=20, blank=True)
    atab_no = models.CharField(max_length=30, blank=True)
    address = models.TextField(
        blank=True, help_text=_("Head office; printed when a branch has none.")
    )
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    website = models.URLField(blank=True)

    def __str__(self) -> str:
        return self.name


class Branch(SoftDeleteModel, AuditedModel):
    """A branch office; its code is used in document numbers."""

    name = models.CharField(max_length=100)
    code = models.CharField(
        max_length=5,
        unique=True,
        validators=[RegexValidator(r"^[A-Z]{2,5}$", _("2–5 upper-case letters."))],
    )
    address = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    # {"mon": ["09:00", "18:00"], …}; lead SLA timers pause outside these hours.
    working_hours = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "branches"
        constraints = [
            models.CheckConstraint(
                condition=Q(code__regex=r"^[A-Z]{2,5}$"), name="company_branch_code_format"
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"

    def printed_address(self) -> str:
        """The branch address, or the head-office address when the branch has none."""
        return self.address or CompanyProfile.load().address


class CompanySettings(SingletonModel, TimeStampedModel, AuditedModel):
    """Company-wide preferences: VAT, SLA and alert windows."""

    vat_enabled = models.BooleanField(default=False)
    vat_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("15.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
    )
    lead_response_minutes = models.PositiveIntegerField(default=30)
    follow_up_reminder_minutes = models.PositiveIntegerField(default=30)
    passport_warning_months = models.PositiveIntegerField(default=6)
    vendor_due_alert_days = models.PositiveIntegerField(default=3)

    class Meta:
        verbose_name_plural = "company settings"
        constraints = [
            models.CheckConstraint(
                condition=Q(vat_rate__gte=0) & Q(vat_rate__lte=100),
                name="company_companysettings_vat_rate_range",
            )
        ]

    def __str__(self) -> str:
        return "Company settings"


def placeholders_in(text: str) -> set[str]:
    """Return the `{placeholder}` names used in `text`."""
    return {name for _lit, name, _spec, _conv in string.Formatter().parse(text) if name}


class MessageTemplate(TimeStampedModel, AuditedModel):
    """An English message template for one purpose and channel (FR-014)."""

    key = models.CharField(max_length=30, choices=TemplateKey.choices)
    channel = models.CharField(max_length=10, choices=TemplateChannel.choices)
    subject = models.CharField(max_length=200, blank=True, help_text=_("Email only."))
    body = models.TextField()
    whatsapp_template_name = models.CharField(
        max_length=100, blank=True, help_text=_("Meta-approved template name (WhatsApp only).")
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["key", "channel"]
        constraints = [
            models.UniqueConstraint(
                fields=["key", "channel"], name="company_messagetemplate_unique"
            ),
            models.CheckConstraint(
                condition=~Q(channel=TemplateChannel.WHATSAPP) | ~Q(whatsapp_template_name=""),
                name="company_messagetemplate_whatsapp_name",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_key_display()} ({self.get_channel_display()})"

    def clean(self) -> None:
        """Reject placeholders the key does not provide."""
        allowed = ALLOWED_PLACEHOLDERS.get(self.key, frozenset())
        try:
            used = placeholders_in(self.body) | placeholders_in(self.subject)
        except ValueError as exc:
            raise ValidationError({"body": _("Unbalanced braces in the template.")}) from exc
        unknown = sorted(used - allowed)
        if unknown:
            raise ValidationError(
                {
                    "body": _("Unknown placeholders: %(names)s. Allowed: %(allowed)s.")
                    % {"names": ", ".join(unknown), "allowed": ", ".join(sorted(allowed))}
                }
            )
        if self.channel == TemplateChannel.WHATSAPP and not self.whatsapp_template_name:
            raise ValidationError({"whatsapp_template_name": _("Required for WhatsApp templates.")})
