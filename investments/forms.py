"""Investments and loans forms."""

from __future__ import annotations

from typing import Any

from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapForm, BootstrapModelForm, DateInput
from finance.models import MoneyAccount
from investments.constants import LoanDirection
from investments.models import Investor


def _accounts() -> Any:
    return MoneyAccount.objects.filter(is_active=True)


class InvestorForm(BootstrapModelForm):
    """Investor details and the optional portal sign-in."""

    class Meta:
        model = Investor
        fields = ["name", "phone", "email", "address", "user", "is_active", "notes"]
        widgets = {
            "phone": forms.TextInput(attrs={"type": "tel", "autocomplete": "tel"}),
            "address": forms.Textarea(attrs={"rows": 2}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }
        labels = {"user": _("Portal sign-in")}
        help_texts = {
            "user": _(
                "A sign-in with the Investor role. The super admin creates it under Staff and sets the password."
            )
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        taken = Investor.objects.exclude(user=None)
        if self.instance.pk:
            taken = taken.exclude(pk=self.instance.pk)
        self.fields["user"].queryset = (  # type: ignore[attr-defined]
            get_user_model()
            .objects.filter(is_active=True, is_staff=False, is_superuser=False)
            .filter(Q(role__name="Investor") | Q(role__isnull=True))
            .exclude(pk__in=taken.values("user"))
        )


class InvestmentForm(BootstrapForm):
    """Capital received."""

    invested_on = forms.DateField(label=_("Date"), widget=DateInput())
    amount = forms.DecimalField(label=_("Amount (৳)"), min_value=1, decimal_places=2)
    profit_share_percent = forms.DecimalField(
        label=_("Share of net profit (%)"), min_value=0.01, max_value=100, decimal_places=2
    )
    received_into = forms.ModelChoiceField(
        label=_("Received into"), queryset=MoneyAccount.objects.none(), required=False
    )
    shares_losses = forms.BooleanField(label=_("Agreement shares losses too"), required=False)
    note = forms.CharField(label=_("Note"), max_length=255, required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("initial", {"invested_on": timezone.localdate()})
        super().__init__(*args, **kwargs)
        self.fields["received_into"].queryset = _accounts()  # type: ignore[attr-defined]


class DistributionForm(BootstrapForm):
    """Period to share."""

    period_start = forms.DateField(label=_("From"), widget=DateInput())
    period_end = forms.DateField(label=_("To"), widget=DateInput())
    label = forms.CharField(label=_("Name"), max_length=40, help_text=_("For example “Q3 2026”."))


class PaidForm(BootstrapForm):
    """How and when shares (or an instalment) were paid."""

    paid_on = forms.DateField(label=_("Paid on"), widget=DateInput())
    account = forms.ModelChoiceField(label=_("Account"), queryset=MoneyAccount.objects.none())
    reference = forms.CharField(label=_("Reference"), max_length=80, required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("initial", {"paid_on": timezone.localdate()})
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = _accounts()  # type: ignore[attr-defined]


class LoanForm(BootstrapForm):
    """New loan and its monthly schedule."""

    direction = forms.ChoiceField(label=_("Type"), choices=LoanDirection.choices)
    counterparty = forms.CharField(label=_("Lender / borrower"), max_length=150)
    principal = forms.DecimalField(label=_("Amount (৳)"), min_value=1, decimal_places=2)
    annual_interest_percent = forms.DecimalField(
        label=_("Interest per year (%)"), min_value=0, max_value=100, decimal_places=2, initial=0
    )
    start_date = forms.DateField(label=_("Loan date"), widget=DateInput())
    first_due_date = forms.DateField(
        label=_("First instalment due"), widget=DateInput(), required=False
    )
    instalments = forms.IntegerField(label=_("Monthly instalments"), min_value=1, max_value=360)
    account = forms.ModelChoiceField(label=_("Money account"), queryset=MoneyAccount.objects.none())
    note = forms.CharField(label=_("Note"), max_length=255, required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("initial", {"start_date": timezone.localdate()})
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = _accounts()  # type: ignore[attr-defined]
