"""Money account and expense category settings screens (contracts/routes.md Accounts)."""

from django.utils.translation import gettext_lazy as _

from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from finance.forms import MoneyAccountForm
from finance.models import MoneyAccount


class MoneyAccountListView(SettingsListView):
    """All money accounts."""

    model = MoneyAccount
    permission_required = "finance.view_moneyaccount"
    title = _("Money accounts")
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

    def get_queryset(self):  # type: ignore[no-untyped-def]
        """With branch names."""
        return super().get_queryset().select_related("branch")


class MoneyAccountCreateView(SettingsCreateView):
    """Add a money account."""

    model = MoneyAccount
    form_class = MoneyAccountForm
    permission_required = "finance.add_moneyaccount"
    title = _("New money account")
    list_url_name = "finance:account-list"


class MoneyAccountUpdateView(SettingsUpdateView):
    """Edit a money account."""

    model = MoneyAccount
    form_class = MoneyAccountForm
    permission_required = "finance.change_moneyaccount"
    title = _("Money account")
    list_url_name = "finance:account-list"


from finance.forms import ExpenseCategoryForm  # noqa: E402
from finance.models import ExpenseCategory  # noqa: E402


class CategoryListView(SettingsListView):
    """Expense categories."""

    model = ExpenseCategory
    permission_required = "finance.view_expensecategory"
    title = _("Expense categories")
    columns = [(_("Order"), "sort_order"), (_("Name"), "name"), (_("Active"), "is_active")]
    create_url_name = "finance:category-new"
    create_perm = "finance.add_expensecategory"
    edit_url_name = "finance:category-edit"


class CategoryCreateView(SettingsCreateView):
    """Add a category."""

    model = ExpenseCategory
    form_class = ExpenseCategoryForm
    permission_required = "finance.add_expensecategory"
    title = _("New expense category")
    list_url_name = "finance:category-list"


class CategoryUpdateView(SettingsUpdateView):
    """Edit or deactivate a category (used categories cannot be deleted: PROTECT)."""

    model = ExpenseCategory
    form_class = ExpenseCategoryForm
    permission_required = "finance.change_expensecategory"
    title = _("Expense category")
    list_url_name = "finance:category-list"
