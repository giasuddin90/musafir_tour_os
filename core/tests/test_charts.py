"""Chart data shared by the report and dues pages (core.charts)."""

from decimal import Decimal as D

from core.charts import pie_data, rate


def test_rate_rounds_to_one_decimal_and_needs_a_base():
    assert rate(1, 3) == D("33.3") and rate(2, 3) == D("66.7")
    assert rate(5, 0) is None


def test_pie_data_groups_the_smallest_slices():
    data = pie_data([(f"S{i}", i) for i in range(1, 9)] + [("Zero", 0)])

    assert data["labels"] == ["S8", "S7", "S6", "S5", "S4", "3 more"]
    assert data["values"] == [8, 7, 6, 5, 4, 6]
    assert data["texts"] == ["8", "7", "6", "5", "4", "6"]
    assert data["total"] == 36 and data["rest"] is True
    assert pie_data([("A", 0)])["labels"] == []


def test_money_pie_writes_amounts_as_text_and_taka():
    data = pie_data([("Air", D("150000.00")), ("Hotel", D("50000.50"))], money=True)

    assert data["values"] == ["150000.00", "50000.50"]
    assert data["texts"] == ["৳1,50,000.00", "৳50,000.50"]
    assert data["shares"] == ["75.0", "25.0"] and data["total"] == "200000.50"
