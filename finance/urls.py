"""Accounts routes (contracts/routes.md Accounts)."""

from django.urls import path

from finance import views, views_api, views_reports, views_settings

app_name = "finance"
urlpatterns = [
    path(
        "settings/money-accounts/",
        views_settings.MoneyAccountListView.as_view(),
        name="account-list",
    ),
    path(
        "settings/money-accounts/new/",
        views_settings.MoneyAccountCreateView.as_view(),
        name="account-new",
    ),
    path(
        "settings/money-accounts/<int:pk>/",
        views_settings.MoneyAccountUpdateView.as_view(),
        name="account-edit",
    ),
    path(
        "settings/expense-categories/",
        views_settings.CategoryListView.as_view(),
        name="category-list",
    ),
    path(
        "settings/expense-categories/new/",
        views_settings.CategoryCreateView.as_view(),
        name="category-new",
    ),
    path(
        "settings/expense-categories/<int:pk>/",
        views_settings.CategoryUpdateView.as_view(),
        name="category-edit",
    ),
    path("accounts/expenses/", views.ExpenseListView.as_view(), name="expense-list"),
    path("accounts/expenses/new/", views.ExpenseCreateView.as_view(), name="expense-new"),
    path("accounts/expenses/<uuid:pk>/", views.ExpenseDetailView.as_view(), name="expense-detail"),
    path("accounts/expenses/<uuid:pk>/edit/", views.ExpenseEditView.as_view(), name="expense-edit"),
    path(
        "accounts/expenses/<uuid:pk>/print/", views.ExpensePrintView.as_view(), name="expense-print"
    ),
    path(
        "accounts/expenses/<uuid:pk>/delete/",
        views.ExpenseDeleteView.as_view(),
        name="expense-delete",
    ),
    path(
        "accounts/expenses/<uuid:pk>/restore/",
        views.ExpenseRestoreView.as_view(),
        name="expense-restore",
    ),
    path(
        "accounts/expenses/<uuid:pk>/receipt/", views.ReceiptView.as_view(), name="expense-receipt"
    ),
    path(
        "accounts/expense-report/", views_reports.ExpenseReportView.as_view(), name="expense-report"
    ),
    path(
        "accounts/expense-report/print/",
        views_reports.ExpenseReportView.as_view(print_mode=True),
        name="expense-report-print",
    ),
    path("accounts/profit-loss/", views_reports.ProfitLossView.as_view(), name="profit-loss"),
    path(
        "accounts/profit-loss/print/",
        views_reports.ProfitLossView.as_view(print_mode=True),
        name="profit-loss-print",
    ),
    path(
        "accounts/profit-loss/rows/",
        views_reports.ProfitLossRowsView.as_view(),
        name="profit-loss-rows",
    ),
    path(
        "api/expenses/duplicate-check/",
        views_api.expense_duplicate_check,
        name="api-expense-duplicate",
    ),
    path("api/invoice-lines/search/", views_api.invoice_line_search, name="api-line-search"),
]
