"""Finance forms."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapModelForm
from finance.models import MoneyAccount


class MoneyAccountForm(BootstrapModelForm):
    """Money account settings form."""

    class Meta:
        model = MoneyAccount
        fields = ["name", "kind", "branch", "is_active"]
        labels = {"name": _("Account name"), "is_active": _("Active")}
        help_texts = {
            "name": _("As staff see it when they pick where money went, e.g. City Bank current."),
            "branch": _("Leave as Every branch, or pick the one branch that uses it."),
            "is_active": _("Inactive accounts can’t be picked for new records. Old ones keep it."),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Name the empty branch choice."""
        super().__init__(*args, **kwargs)
        self.fields["branch"].empty_label = _("Every branch")  # type: ignore[attr-defined]


from django import forms  # noqa: E402

from core.forms import BootstrapForm, DateInput  # noqa: E402
from core.validators import validate_document  # noqa: E402
from finance.models import ExpenseCategory  # noqa: E402


class ExpenseForm(BootstrapForm):
    """One short, mobile-first expense form (FR-055)."""

    spent_on = forms.DateField(label=_("Date"), widget=DateInput())
    category = forms.ModelChoiceField(
        label=_("Category"), queryset=ExpenseCategory.objects.filter(is_active=True)
    )
    amount = forms.DecimalField(
        label=_("Amount (৳)"),
        min_value=0.01,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"inputmode": "decimal", "step": "0.01"}),
    )
    paid_from = forms.ModelChoiceField(
        label=_("Paid from"), queryset=MoneyAccount.objects.filter(is_active=True)
    )
    payee = forms.CharField(label=_("Payee"), required=False, max_length=120)
    note = forms.CharField(
        label=_("Note"), required=False, widget=forms.Textarea(attrs={"rows": 2})
    )
    receipt = forms.FileField(
        label=_("Receipt photo or PDF"),
        required=False,
        validators=[validate_document],
        widget=forms.ClearableFileInput(
            attrs={"accept": "image/jpeg,image/png,application/pdf", "capture": "environment"}
        ),
    )
    invoice_line = forms.IntegerField(
        label=_("Invoice line (optional)"), required=False, widget=forms.HiddenInput
    )
    line_query = forms.CharField(
        label=_("Link to a booking (invoice no., customer, PNR)"), required=False
    )
    confirm_duplicate = forms.BooleanField(
        label=_("Save even though it looks like a duplicate"), required=False
    )

    def __init__(self, *args: Any, branch: Any = None, editing: Any = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if branch is not None:
            from django.db.models import Q

            self.fields["paid_from"].queryset = MoneyAccount.objects.filter(is_active=True).filter(  # type: ignore[attr-defined]  # noqa: E501
                Q(branch__isnull=True) | Q(branch=branch)
            )
        if editing is not None:
            self.fields["category"].queryset = ExpenseCategory.objects.filter(  # type: ignore[attr-defined]
                models_q_active_or(editing.category_id)
            )
            self.fields["paid_from"].queryset = MoneyAccount.objects.filter(  # type: ignore[attr-defined]
                models_q_active_or(editing.paid_from_id)
            )


def models_q_active_or(pk: Any) -> Any:
    """Active rows or the one already chosen."""
    from django.db.models import Q

    return Q(is_active=True) | Q(pk=pk)


class ExpenseCategoryForm(BootstrapModelForm):
    """Expense category settings (deactivate only once used)."""

    class Meta:
        model = ExpenseCategory
        fields = ["name", "sort_order", "is_active"]
        labels = {"sort_order": _("Order"), "is_active": _("Active")}
        help_texts = {
            "is_active": _(
                "Inactive categories can’t be picked for new expenses. Old ones keep it."
            ),
        }
