"""Data migration 0003: old refund notes get the branch that numbered them, and it reverses."""

import datetime as dt
from decimal import Decimal

import pytest

from core.tests.migration_helpers import latest, make_base_rows, migrate

BEFORE = [("sales", "0002_refundpayout_branch")]
AFTER = [("sales", "0003_fill_refundpayout_branch")]


@pytest.mark.django_db(transaction=True)
def test_fill_branch_from_the_number_then_the_customer():
    back_to = latest("sales")
    try:
        apps = migrate(BEFORE)
        rows = make_base_rows(apps)
        cash = apps.get_model("finance", "MoneyAccount").objects.create(
            name="Cash", kind="CASH", branch=rows["dhk"]
        )
        Payout = apps.get_model("sales", "CustomerRefundPayout")
        common = {
            "customer": rows["customer"],
            "amount": Decimal("100"),
            "paid_on": dt.date(2026, 1, 5),
            "method": "CASH",
            "paying_account": cash,
            "paid_by": rows["user"],
        }
        ctg = Payout.objects.create(number="RFN-CTG-2026-00001", **common)
        odd = Payout.objects.create(number="OLD-0001", **common)

        apps = migrate(AFTER)
        Payout = apps.get_model("sales", "CustomerRefundPayout")
        assert Payout.objects.get(pk=ctg.pk).branch_id == rows["ctg"].pk
        assert Payout.objects.get(pk=odd.pk).branch_id == rows["dhk"].pk

        apps = migrate(BEFORE)
        Payout = apps.get_model("sales", "CustomerRefundPayout")
        assert not Payout.objects.filter(branch__isnull=False).exists()
    finally:
        migrate(back_to)
