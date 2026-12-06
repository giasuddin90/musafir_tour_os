"""Investments choices."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class InvestmentStatus(models.TextChoices):
    """Whether the capital is still in the business."""

    ACTIVE = "ACTIVE", _("Active")
    WITHDRAWN = "WITHDRAWN", _("Withdrawn")


class RunStatus(models.TextChoices):
    """Profit distribution: Draft (recalculable) → Approved (investors see it) → Paid."""

    DRAFT = "DRAFT", _("Draft")
    APPROVED = "APPROVED", _("Approved")
    PAID = "PAID", _("Paid")


class LoanDirection(models.TextChoices):
    """Who lent to whom."""

    TAKEN = "TAKEN", _("Loan taken")
    GIVEN = "GIVEN", _("Loan given")


class LoanStatus(models.TextChoices):
    """Loan state."""

    ACTIVE = "ACTIVE", _("Active")
    CLOSED = "CLOSED", _("Repaid")


RUN_TONE = {RunStatus.DRAFT: "neutral", RunStatus.APPROVED: "info", RunStatus.PAID: "success"}
INTEREST_CATEGORY = "Loan interest"
