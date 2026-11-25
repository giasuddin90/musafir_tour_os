"""T020: money accounts."""

import pytest
from django.db import IntegrityError, transaction

from core.exceptions import DomainError
from finance.models import MoneyAccount
from finance.services import money_account_for
from finance.tests.factories import MoneyAccountFactory

pytestmark = pytest.mark.django_db


def test_name_is_unique_case_insensitive():
    MoneyAccountFactory(name="City Bank current")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            MoneyAccount.objects.create(name="CITY BANK CURRENT", kind="BANK")


@pytest.mark.parametrize(
    "kind,method",
    [
        ("CASH", "CASH"),
        ("BANK", "BANK_TRANSFER"),
        ("BKASH", "BKASH"),
        ("NAGAD", "NAGAD"),
        ("CARD", "CARD"),
    ],
)
def test_matching_kind_is_accepted(kind, method, branch):
    account = MoneyAccountFactory(kind=kind)
    assert money_account_for(account.pk, method, branch) == account


def test_wrong_kind_inactive_or_other_branch_is_refused(branch, other_branch):
    cash = MoneyAccountFactory(kind="CASH")
    with pytest.raises(DomainError) as err:
        money_account_for(cash.pk, "BKASH", branch)
    assert err.value.code == "ACCOUNT_METHOD_MISMATCH"
    inactive = MoneyAccountFactory(kind="CASH", is_active=False)
    with pytest.raises(DomainError):
        money_account_for(inactive.pk, "CASH", branch)
    ctg_only = MoneyAccountFactory(kind="CASH", branch=other_branch)
    with pytest.raises(DomainError):
        money_account_for(ctg_only.pk, "CASH", branch)
    with pytest.raises(DomainError):
        money_account_for(None, "CASH", branch)
