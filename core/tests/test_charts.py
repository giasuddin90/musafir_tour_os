"""Chart data shared by the report and dues pages (core.charts)."""

from decimal import Decimal as D

from core.charts import chart_rows, column_data, pie_data, rate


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


def test_column_data_keeps_order_and_zero_months():
    data = column_data([("Oct 2026", D("0")), ("Nov 2026", D("1500.5"))], money=True)

    assert data["kind"] == "columns"
    assert data["labels"] == ["Oct 2026", "Nov 2026"]
    assert data["values"] == ["0.00", "1500.50"]
    assert data["texts"] == ["৳0.00", "৳1,500.50"]
    assert column_data([("A", 3)])["values"] == [3] and column_data([("A", 3)])["texts"] == ["3"]
    # Without marks the latest column stands out; marks pick the columns of the chosen period.
    assert data["marked"] == [False, True]
    assert column_data([("A", 1), ("B", 2)], marked=[True, True])["marked"] == [True, True]


def test_chart_rows_write_each_figure_with_its_share():
    pie = pie_data([("Air", D("300")), ("Hotel", D("100"))], money=True)
    assert chart_rows(pie) == [("Air", "৳300.00 (75.0%)"), ("Hotel", "৳100.00 (25.0%)")]
    assert chart_rows(column_data([("Nov 2026", 4)])) == [("Nov 2026", "4")]
