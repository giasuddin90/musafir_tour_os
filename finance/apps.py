"""Simple accounting: money accounts, expenses, expense report and profit & loss."""

from django.apps import AppConfig


class FinanceConfig(AppConfig):
    """Finance ("Accounts") app configuration."""

    name = "finance"
    verbose_name = "Accounts"
