"""T015: money helpers and the bdt filter."""

from decimal import Decimal

import pytest

from core.money import format_bdt, percent_of, to_money
from core.templatetags.money import bdt


@pytest.mark.parametrize(
    "value,expected",
    [
        (Decimal("150000"), "৳1,50,000.00"),
        (Decimal("1500"), "৳1,500.00"),
        (Decimal("83000"), "৳83,000.00"),
        (Decimal("12345678.5"), "৳1,23,45,678.50"),
        (Decimal("0"), "৳0.00"),
        (Decimal("-7000"), "-৳7,000.00"),
        (Decimal("999"), "৳999.00"),
    ],
)
def test_format_bdt(value, expected):
    assert format_bdt(value) == expected


def test_bdt_filter_without_paisa():
    assert bdt(Decimal("1500.49"), 0) == "৳1,500"
    assert bdt(None) == ""


def test_round_half_up():
    assert to_money("2.345") == Decimal("2.35")
    assert to_money("2.344") == Decimal("2.34")
    assert to_money(0.1 + 0.2) == Decimal("0.30")
    assert percent_of(Decimal("10000"), Decimal("15")) == Decimal("1500.00")
    assert percent_of(Decimal("333.33"), Decimal("15")) == Decimal("50.00")


def test_to_money_rejects_text():
    with pytest.raises(ValueError):
        to_money("abc")
