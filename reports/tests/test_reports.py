"""Story 8: reports match the records behind them, honour filters and permissions, and export."""

import datetime as dt
import io
import zipfile
from decimal import Decimal as D

import pytest
from django.urls import reverse

from reports.definitions import BY_KEY, Filters
from sales.services import record_payment
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db

NOV = Filters(dt.date(2026, 11, 1), dt.date(2026, 11, 30))


def _pay(inv, customer, seller, cash, amount):
    record_payment(
        customer,
        {"amount": amount, "method": "CASH", "receiving_account": cash},
        [{"invoice": inv, "amount": amount}],
        seller,
    )


def test_sales_by_service_totals_and_margin(now, manager, seller, customer, abc):
    make_invoice(customer, seller, [ticket_line(abc), visa_line()])
    make_invoice(customer, seller, [ticket_line(abc, price="50000", cost="45000")])
    result = BY_KEY["sales-by-service"].build(manager, NOV)
    rows = {r.cells[0]: r.cells for r in result.rows}
    assert rows["Air ticket"][1:5] == [2, D("130000.00"), D("117000.00"), D("13000.00")]
    assert rows["Visa"][2] == D("3000.00")
    assert result.total[2] == D("133000.00") and result.total[4] == D("16000.00")
    only_visa = BY_KEY["sales-by-service"].build(
        manager, Filters(NOV.start, NOV.end, service="VISA")
    )
    assert [r.cells[0] for r in only_visa.rows] == ["Visa"]


def test_margin_hidden_without_cost_permission(now, make_user, seller, customer, abc):
    from core.constants import DataLevel, Module

    viewer = make_user(perms=["sales.view_invoice"], levels={Module.SALES: DataLevel.COMPANY})
    make_invoice(customer, seller, [ticket_line(abc)])
    result = BY_KEY["sales-by-service"].build(viewer, NOV)
    assert [c.label for c in result.columns] == ["Service line", "Bookings", "Sales"]


def test_sales_exec_sees_only_own_sales(now, make_user, seller, customer, abc):
    from core.constants import DataLevel, Module

    other = make_user(
        perms=["sales.view_invoice"], levels={Module.SALES: DataLevel.OWN}, name="Other"
    )
    make_invoice(customer, seller, [visa_line()])
    assert BY_KEY["sales-by-service"].build(other, NOV).rows == []


def test_receivables_ageing_buckets(now, manager, seller, customer, cash):
    make_invoice(
        customer,
        seller,
        [visa_line(price="10000")],
        issue_date=dt.date(2026, 11, 1),
        due_date=dt.date(2026, 11, 5),
    )
    fresh = make_invoice(
        customer,
        seller,
        [visa_line(price="4000")],
        issue_date=dt.date(2026, 11, 24),
        due_date=dt.date(2026, 11, 30),
    )
    paid = make_invoice(customer, seller, [visa_line(price="2000")])
    _pay(paid, customer, seller, cash, "2000")
    result = BY_KEY["receivables"].build(manager, Filters(NOV.start, dt.date(2026, 11, 24)))
    rows = {r.cells[0]: r.cells for r in result.rows}
    assert rows["Not yet due"][1:] == [1, D("4000.00")]
    assert rows["16–30 days late"][1:] == [1, D("10000.00")]
    assert result.total[2] == D("14000.00")
    assert fresh.number


def test_employee_performance_with_target(now, manager, seller, customer, cash):
    from hr.models import Employee
    from hr.services import set_sales_target

    emp = Employee.objects.create(
        code="E1",
        full_name="Seller",
        user=seller,
        designation="Sales",
        joined_on=dt.date(2025, 1, 1),
    )
    set_sales_target(emp, dt.date(2026, 11, 1), "100000")
    make_invoice(customer, seller, [visa_line(price="25000")])
    result = BY_KEY["employee-performance"].build(manager, NOV)
    row = result.rows[0].cells
    assert (
        row[0] == "Seller"
        and row[4] == D("25000.00")
        and row[5] == D("100000.00")
        and row[6] == D("25.0")
    )


def test_money_flow_by_day(now, manager, seller, customer, cash):
    inv = make_invoice(customer, seller, [visa_line(price="8000")])
    _pay(inv, customer, seller, cash, "8000")
    result = BY_KEY["money-flow"].build(manager, NOV)
    assert result.rows[0].cells[0] == dt.date(2026, 11, 24) and result.total[1] == D("8000.00")
    assert result.total[5] == D("8000.00")


def test_report_page_filters_excel_and_print(client, now, manager, seller, customer, abc):
    make_invoice(customer, seller, [ticket_line(abc)])
    client.force_login(manager)
    assert client.get(reverse("reports:index"))["Location"].endswith("/reports/sales-by-service/")
    html = client.get(reverse("reports:report", args=["sales-by-service"])).content.decode()
    for text in (
        "RP-01",
        "Sales by service line",
        "November 2026",
        "Export Excel",
        "Download PDF",
        "Air ticket",
        "Gross profit",
    ):
        assert text in html, text
    for key in BY_KEY:
        assert (
            client.get(reverse("reports:report", args=[key]) + "?period=year").status_code == 200
        ), key
    response = client.get(
        reverse("reports:report", args=["sales-by-service"]) + "?format=xlsx&service=AIR_TICKET"
    )
    assert response["Content-Type"].startswith("application/vnd.openxmlformats")
    sheet = zipfile.ZipFile(io.BytesIO(response.content)).read("xl/worksheets/sheet1.xml").decode()
    assert "Sales by service line" in sheet and "Air ticket" in sheet and "80000.00" in sheet
    printed = client.get(
        reverse("reports:print", args=["sales-by-service"]) + "?start=2026-11-01&end=2026-11-24"
    ).content.decode()
    assert "01 Nov 2026 – 24 Nov 2026" in printed and "Air ticket" in printed


def test_reports_hidden_by_permission(client, make_user):
    user = make_user(perms=["crm.view_lead"])
    client.force_login(user)
    assert client.get(reverse("reports:report", args=["sales-by-service"])).status_code == 404
    assert client.get(reverse("reports:report", args=["lead-channels"])).status_code == 200
    client.force_login(make_user(perms=[]))
    assert client.get(reverse("reports:index")).status_code == 404


def test_report_page_in_expense_report_style_with_paged_rows(
    client, now, manager, seller, customer, abc, monkeypatch
):
    make_invoice(customer, seller, [ticket_line(abc), visa_line()])
    monkeypatch.setattr("reports.views.PAGE_SIZE", 1)
    client.force_login(manager)
    url = reverse("reports:report", args=["sales-by-service"])
    resp = client.get(url)
    body = resp.content.decode()
    assert "ven-filterbar" in body and "ven-kpis" in body and "Clear all" not in body
    # One row a page here; the total row still covers both services.
    assert len(resp.context["rows_page"]) == 1 and "?page=2#rows" in body
    assert resp.context["total"][2][0] == resp.context["tiles"][0][1]  # Sales: every row
    assert resp.context["total"][2][0] in body
    assert len(client.get(url, {"page": "2"}).context["rows_page"]) == 1
    assert "Clear all" in client.get(url, {"service": "VISA"}).content.decode()
    # Exports and print keep every row and drop the page.
    assert "page=" not in client.get(url, {"page": "2"}).context["query"]
