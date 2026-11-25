"""Finance fixtures: categories, accounts and an accounts officer."""

import pytest

from core.constants import DataLevel, Module
from sales.tests.conftest import abc, approver, bkash, cash, customer, seller  # noqa: F401

ACCOUNTS = [
    "finance.view_expense",
    "finance.add_expense",
    "finance.change_expense",
    "finance.delete_expense",
    "finance.view_profit_loss",
    "sales.view_invoice",
    "sales.view_cost_price",
]


@pytest.fixture
def accountant(make_user):
    return make_user(
        perms=ACCOUNTS,
        levels={Module.FINANCE: DataLevel.COMPANY, Module.SALES: DataLevel.COMPANY},
        name="Accounts",
    )


@pytest.fixture
def cats(db):
    from finance.seed import CATEGORIES
    from finance.models import ExpenseCategory

    return {
        name: ExpenseCategory.objects.create(name=name, sort_order=i)
        for i, name in enumerate(CATEGORIES)
    }


@pytest.fixture
def bank(db):
    from finance.tests.factories import MoneyAccountFactory

    return MoneyAccountFactory(kind="BANK", name="City Bank current")
