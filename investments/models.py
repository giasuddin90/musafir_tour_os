"""Investments and loans (data-model.md investments, FR-060…FR-063).

Investor capital, loan principal and profit distributions are not expenses; only loan interest paid becomes a
`finance.Expense` (FR-049), so the profit & loss stays the single source for net profit.
"""

from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q, Sum

from audit.mixins import AuditedModel
from core.models import TimeStampedModel, UUIDModel
from investments.constants import InvestmentStatus, LoanDirection, LoanStatus, RunStatus

ZERO = Decimal("0.00")
PERCENT = [MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))]


class Investor(UUIDModel, AuditedModel):
    """A person or company that invested capital; `user` is their read-only portal sign-in."""

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="investor",
    )
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        permissions = [("view_investor_statements", "Can see investor statements")]

    def __str__(self) -> str:
        return self.name

    def total_invested(self) -> Decimal:
        """Active capital."""
        return (
            self.investments.filter(status=InvestmentStatus.ACTIVE).aggregate(t=Sum("amount"))["t"]
            or ZERO
        )

    def profit_paid(self) -> Decimal:
        """Distributions already paid."""
        return (
            ProfitDistribution.objects.filter(investor=self, run__status=RunStatus.PAID).aggregate(
                t=Sum("amount")
            )["t"]
            or ZERO
        )


class Investment(UUIDModel, AuditedModel):
    """Capital put in on a date with a share of each period's net profit."""

    number = models.CharField(max_length=30, unique=True)
    investor = models.ForeignKey(Investor, on_delete=models.PROTECT, related_name="investments")
    invested_on = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    profit_share_percent = models.DecimalField(max_digits=5, decimal_places=2, validators=PERCENT)
    shares_losses = models.BooleanField(
        default=False, help_text="Only when the agreement says the investor also carries losses."
    )
    received_into = models.ForeignKey(
        "finance.MoneyAccount",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="investments",
    )
    status = models.CharField(
        max_length=10, choices=InvestmentStatus.choices, default=InvestmentStatus.ACTIVE
    )
    withdrawn_on = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["invested_on", "number"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="inv_investment_amount_positive")
        ]

    def __str__(self) -> str:
        return self.number


class DistributionRun(UUIDModel, AuditedModel):
    """Profit sharing for one period, from the P&L net profit (FR-061)."""

    period_start = models.DateField()
    period_end = models.DateField()
    label = models.CharField(max_length=40)
    net_profit = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=10, choices=RunStatus.choices, default=RunStatus.DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_on = models.DateField(null=True, blank=True)
    paid_from = models.ForeignKey(
        "finance.MoneyAccount",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="distribution_runs",
    )

    class Meta:
        ordering = ["-period_end"]
        constraints = [
            models.UniqueConstraint(fields=["period_start", "period_end"], name="inv_run_unique"),
            models.CheckConstraint(
                condition=Q(period_end__gte=models.F("period_start")), name="inv_run_dates"
            ),
        ]

    def __str__(self) -> str:
        return f"Profit share {self.label}"

    def total(self) -> Decimal:
        """Σ distributions."""
        return self.distributions.aggregate(t=Sum("amount"))["t"] or ZERO


class ProfitDistribution(TimeStampedModel):
    """One investment's share in a run (a snapshot; recalculated only while Draft)."""

    run = models.ForeignKey(DistributionRun, on_delete=models.CASCADE, related_name="distributions")
    investment = models.ForeignKey(
        Investment, on_delete=models.PROTECT, related_name="distributions"
    )
    investor = models.ForeignKey(Investor, on_delete=models.PROTECT, related_name="distributions")
    share_percent = models.DecimalField(max_digits=5, decimal_places=2)
    days_invested = models.PositiveIntegerField()
    period_days = models.PositiveIntegerField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["investor__name", "investment__number"]
        constraints = [
            models.UniqueConstraint(fields=["run", "investment"], name="inv_distribution_once")
        ]

    def __str__(self) -> str:
        return f"{self.investment} · {self.run.label}"


class Loan(UUIDModel, AuditedModel):
    """A loan taken (we owe) or given (we are owed) with a repayment schedule (FR-062)."""

    number = models.CharField(max_length=30, unique=True)
    direction = models.CharField(max_length=6, choices=LoanDirection.choices)
    counterparty = models.CharField(max_length=150, help_text="Lender or borrower.")
    principal = models.DecimalField(max_digits=14, decimal_places=2)
    annual_interest_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=ZERO, validators=PERCENT
    )
    start_date = models.DateField(help_text="Date the money moved.")
    first_due_date = models.DateField()
    instalments = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(360)]
    )
    account = models.ForeignKey(
        "finance.MoneyAccount", on_delete=models.PROTECT, related_name="loans"
    )
    branch = models.ForeignKey("company.Branch", on_delete=models.PROTECT, related_name="loans")
    status = models.CharField(max_length=10, choices=LoanStatus.choices, default=LoanStatus.ACTIVE)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["status", "-start_date"]
        constraints = [
            models.CheckConstraint(condition=Q(principal__gt=0), name="inv_loan_principal_positive")
        ]

    def __str__(self) -> str:
        return f"{self.number} · {self.counterparty}"


class LoanInstalment(TimeStampedModel, AuditedModel):
    """One scheduled repayment; interest paid on a loan taken becomes an expense (FR-049)."""

    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="schedule")
    number = models.PositiveIntegerField()
    due_date = models.DateField(db_index=True)
    principal_part = models.DecimalField(max_digits=14, decimal_places=2)
    interest_part = models.DecimalField(max_digits=14, decimal_places=2)
    paid_on = models.DateField(null=True, blank=True)
    paid_account = models.ForeignKey(
        "finance.MoneyAccount",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="loan_instalments",
    )
    reference = models.CharField(max_length=80, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    interest_expense = models.OneToOneField(
        "finance.Expense",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="loan_instalment",
    )

    class Meta:
        ordering = ["loan", "number"]
        constraints = [
            models.UniqueConstraint(fields=["loan", "number"], name="inv_instalment_number_unique")
        ]

    def __str__(self) -> str:
        return f"{self.loan.number} #{self.number}"

    @property
    def amount(self) -> Decimal:
        """Principal + interest."""
        return self.principal_part + self.interest_part

    @property
    def is_paid(self) -> bool:
        """Recorded as paid / received."""
        return self.paid_on is not None
