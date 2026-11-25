"""T140: possible duplicate expenses."""

import pytest
from django.utils import timezone

from finance.services import delete_expense, possible_duplicate_expenses, record_expense

pytestmark = pytest.mark.django_db


def test_duplicate_rules(client, accountant, cats, bank):
    day = timezone.localdate()
    first = record_expense(
        {
            "spent_on": day,
            "category": cats["Office rent"],
            "amount": "6000",
            "paid_from": bank,
            "payee": "Rahim Properties",
        },
        None,
        accountant,
    )
    assert (
        possible_duplicate_expenses(day, "6000.00", cats["Office rent"], "rahim properties").get()
        == first
    )
    assert not possible_duplicate_expenses(day, "6000", cats["Office rent"], "Other").exists()
    client.force_login(accountant)
    data = client.get(
        f"/api/expenses/duplicate-check/?spent_on={day}&amount=6000.00"
        f"&category={cats['Office rent'].pk}&payee=Rahim%20Properties"
    ).json()
    assert data["duplicate"] is True and data["expense"]["number"] == first.number
    record_expense(
        {
            "spent_on": day,
            "category": cats["Office rent"],
            "amount": "6000",
            "paid_from": bank,
            "payee": "Rahim Properties",
        },
        None,
        accountant,
    )
    delete_expense(first, accountant)
    assert (
        possible_duplicate_expenses(day, "6000", cats["Office rent"], "Rahim Properties").count()
        == 1
    )
