"""Finance models (data-model.md finance). No chart of accounts, journal or stored balances."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from audit.mixins import AuditedModel
from core.constants import Module
from core.models import SoftDeleteModel, TimeStampedModel, UUIDModel
from core.querysets import SoftDeleteManager, SoftDeleteQuerySet
from core.validators import UUIDUploadTo, validate_document
from finance.constants import KIND_ICONS, AccountKind


class MoneyAccount(TimeStampedModel, AuditedModel):
    """A label for where money is received into or paid from (FR-054). No balance is kept."""

    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=AccountKind.choices)
    branch = models.ForeignKey(
        "company.Branch",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="money_accounts",
        help_text="Empty = usable by every branch.",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="finance_moneyaccount_name_ci_unique")
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def kind_icon(self) -> str:
        """Bootstrap Icons name for this account's kind (cash, bank, wallet, card)."""
        return KIND_ICONS[self.kind]


class ExpenseCategory(TimeStampedModel, AuditedModel):
    """Expense categories (FR-055a); deactivated, never deleted, once used."""

    name = models.CharField(max_length=60)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "expense categories"
        constraints = [
            models.UniqueConstraint(Lower("name"), name="finance_expensecategory_name_ci_unique")
        ]

    def __str__(self) -> str:
        return self.name


class ExpenseQuerySet(SoftDeleteQuerySet):
    """Expenses filtered by the FINANCE data level (owner = who recorded it)."""

    scope_module = Module.FINANCE


class Expense(UUIDModel, SoftDeleteModel, AuditedModel):
    """An office or operating expense (FR-055)."""

    number = models.CharField(max_length=30, unique=True)
    spent_on = models.DateField(db_index=True)
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, related_name="expenses")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_from = models.ForeignKey(MoneyAccount, on_delete=models.PROTECT, related_name="expenses")
    payee = models.CharField(max_length=120, blank=True)
    note = models.TextField(blank=True)
    receipt = models.FileField(
        upload_to=UUIDUploadTo("receipts"), blank=True, validators=[validate_document]
    )
    invoice_line = models.ForeignKey(
        "sales.InvoiceLine",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="expenses",
    )
    branch = models.ForeignKey("company.Branch", on_delete=models.PROTECT, related_name="expenses")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_expenses"
    )

    objects = SoftDeleteManager.from_queryset(ExpenseQuerySet)()  # type: ignore[misc,assignment]

    all_objects = SoftDeleteManager.from_queryset(ExpenseQuerySet)(include_deleted=True)  # type: ignore[misc,assignment]  # noqa: E501

    class Meta:
        ordering = ["-spent_on", "-created_at"]
        permissions = [("view_profit_loss", "Can see the profit & loss statement")]
        indexes = [models.Index(fields=["branch", "spent_on"], name="finance_exp_branch_day_idx")]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="finance_expense_amount_positive"
            )
        ]

    def __str__(self) -> str:
        return self.number
