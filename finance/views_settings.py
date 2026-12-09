"""Money account and expense category settings screens (contracts/routes.md Accounts)."""

from typing import Any

from django.db.models import Count, Q
from django.utils.translation import gettext_lazy as _

from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from finance.forms import MoneyAccountForm
from finance.models import MoneyAccount


class MoneyAccountListView(SettingsListView):
    """All money accounts."""

    model = MoneyAccount
    permission_required = "finance.view_moneyaccount"
    rows_template = "finance/settings/_account_rows.html"
    title = _("Money accounts")
    intro = _("Where money is received into or paid from. Balances aren’t kept here.")
    create_label = _("Add money account")
    empty_text = _("No money accounts yet. Add the cash box, bank account or wallet you use.")
    empty_icon = "wallet2"
    search_label = _("Account name")
    columns = [
        (_("Name"), "name"),
        (_("Kind"), "get_kind_display"),
        (_("Branch"), "branch"),
        (_("Active"), "is_active"),
    ]
    create_url_name = "finance:account-new"
    create_perm = "finance.add_moneyaccount"
    edit_url_name = "finance:account-edit"
    search_fields = ("name",)

    def get_queryset(self) -> Any:
        """With branch names."""
        return super().get_queryset().select_related("branch")


class MoneyAccountCreateView(SettingsCreateView):
    """Add a money account."""

    model = MoneyAccount
    form_class = MoneyAccountForm
    permission_required = "finance.add_moneyaccount"
    fields_template = "finance/settings/_account_fields.html"
    help_template = "finance/settings/_account_help.html"
    title = _("New money account")
    submit_label = _("Add money account")
    list_url_name = "finance:account-list"


class MoneyAccountUpdateView(SettingsUpdateView):
    """Edit a money account."""

    model = MoneyAccount
    form_class = MoneyAccountForm
    permission_required = "finance.change_moneyaccount"
    fields_template = "finance/settings/_account_fields.html"
    help_template = "finance/settings/_account_help.html"
    title = _("Money account")
    list_url_name = "finance:account-list"


from finance.forms import ExpenseCategoryForm  # noqa: E402
from finance.models import ExpenseCategory  # noqa: E402


class CategoryListView(SettingsListView):
    """Expense categories."""

    model = ExpenseCategory
    permission_required = "finance.view_expensecategory"
    rows_template = "finance/settings/_category_rows.html"
    title = _("Expense categories")
    intro = _("Every expense has one. Profit & loss and the expense report total by category.")
    create_label = _("Add category")
    empty_text = _("No expense categories yet. Add the ones you spend on most, such as rent.")
    empty_icon = "tags"
    columns = [(_("Order"), "sort_order"), (_("Name"), "name"), (_("Active"), "is_active")]
    create_url_name = "finance:category-new"
    create_perm = "finance.add_expensecategory"
    edit_url_name = "finance:category-edit"

    def get_queryset(self) -> Any:
        """With the number of expenses filed under each (deleted ones left out)."""
        return (
            super()
            .get_queryset()
            .annotate(expense_count=Count("expenses", filter=Q(expenses__deleted_at__isnull=True)))
            # Meta.ordering is dropped from GROUP BY queries, so order again.
            .order_by("sort_order", "name")
        )


class CategoryCreateView(SettingsCreateView):
    """Add a category."""

    model = ExpenseCategory
    form_class = ExpenseCategoryForm
    permission_required = "finance.add_expensecategory"
    fields_template = "finance/settings/_category_fields.html"
    help_template = "finance/settings/_category_help.html"
    title = _("New expense category")
    submit_label = _("Add category")
    list_url_name = "finance:category-list"


class CategoryUpdateView(SettingsUpdateView):
    """Edit or deactivate a category (used categories cannot be deleted: PROTECT)."""

    model = ExpenseCategory
    form_class = ExpenseCategoryForm
    permission_required = "finance.change_expensecategory"
    fields_template = "finance/settings/_category_fields.html"
    help_template = "finance/settings/_category_help.html"
    title = _("Expense category")
    list_url_name = "finance:category-list"
