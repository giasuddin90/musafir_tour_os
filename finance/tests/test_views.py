"""T145: finance views."""

import datetime as dt

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from audit.models import AuditEntry
from finance.models import Expense

pytestmark = pytest.mark.django_db
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


def test_sales_executive_sees_nothing(client, make_user):
    exec_ = make_user(perms=["crm.view_lead", "sales.view_invoice"])
    client.force_login(exec_)
    for path in (
        "/accounts/profit-loss/",
        "/accounts/expenses/",
        "/accounts/expense-report/",
        "/accounts/profit-loss/rows/?figure=sales",
    ):
        assert client.get(path).status_code == 404
    assert "/accounts/" not in client.get("/").content.decode()


def test_no_journal_or_chart(client, accountant):
    client.force_login(accountant)
    assert client.get("/accounts/journals/").status_code == 404
    assert client.get("/accounts/chart/").status_code == 404


def test_expense_form_receipt_and_detail(client, accountant, cats, bank):
    client.force_login(accountant)
    assert client.get("/accounts/expenses/new/").status_code == 200
    data = {
        "spent_on": timezone.localdate().isoformat(),
        "category": cats["Office rent"].pk,
        "amount": "6000",
        "paid_from": bank.pk,
        "payee": "Rahim Properties",
        "receipt": SimpleUploadedFile("receipt.png", PNG),
    }
    response = client.post("/accounts/expenses/new/", data)
    assert response.status_code == 302
    expense = Expense.objects.get()
    assert expense.receipt.name.startswith("receipts/")
    receipt = client.get(f"/accounts/expenses/{expense.pk}/receipt/")
    assert receipt.status_code == 200 and receipt["Cache-Control"] == "private, no-store"
    dup = client.post("/accounts/expenses/new/", {**data, "receipt": ""})
    assert dup.status_code == 200 and b"Possible duplicate" in dup.content
    bad = client.post(
        "/accounts/expenses/new/",
        {**data, "payee": "x", "receipt": SimpleUploadedFile("r.pdf", b"MZ" * 20)},
    )
    assert bad.status_code == 200
    assert client.get(f"/accounts/expenses/{expense.pk}/").status_code == 200
    client.post(f"/accounts/expenses/{expense.pk}/delete/")
    assert client.get("/accounts/expenses/?deleted=1").status_code == 200
    client.post(f"/accounts/expenses/{expense.pk}/restore/")
    assert Expense.objects.filter(pk=expense.pk).exists()


def test_reports_print_and_csv(client, accountant, cats, bank):
    from finance.services import record_expense

    record_expense(
        {"category": cats["Office rent"], "amount": "6000", "paid_from": bank}, None, accountant
    )
    client.force_login(accountant)
    assert client.get("/accounts/expense-report/").status_code == 200
    assert client.get("/accounts/expense-report/print/").status_code == 200
    csv_response = client.get("/accounts/expense-report/?format=csv")
    body = b"".join(csv_response.streaming_content).decode("utf-8")
    assert body.startswith("﻿") and "Office rent" in body and "Period" in body.splitlines()[1]
    assert AuditEntry.objects.filter(action="EXPORT").exists()
    assert client.get("/accounts/profit-loss/").status_code == 200
    assert client.get("/accounts/profit-loss/print/").status_code == 200
    assert client.get("/accounts/profit-loss/?format=csv").status_code == 200
    rows = client.get(f"/accounts/profit-loss/rows/?figure=expenses&key={cats['Office rent'].pk}")
    assert rows.status_code == 200 and b"6,000.00" in rows.content


def test_invoice_line_search_json(client, accountant, seller, customer):
    from sales.tests.factories import make_invoice, visa_line

    inv = make_invoice(customer, seller, [visa_line()])
    client.force_login(accountant)
    data = client.get(f"/api/invoice-lines/search/?q={inv.number}").json()
    assert data["results"][0]["id"] == inv.lines.get().pk


def test_expense_form_works_without_js_and_links_line(
    client, accountant, cats, bank, seller, customer
):
    from sales.tests.factories import make_invoice, visa_line

    inv = make_invoice(customer, seller, [visa_line()])
    line = inv.lines.get()
    client.force_login(accountant)
    page = client.get(f"/accounts/expenses/new/?line={line.pk}").content.decode()
    assert inv.number in page
    client.post(
        "/accounts/expenses/new/",
        {
            "spent_on": dt.date.today().isoformat(),
            "category": cats["Booking-related costs"].pk,
            "amount": "500",
            "paid_from": bank.pk,
            "invoice_line": line.pk,
        },
    )
    assert Expense.objects.get().invoice_line == line
    detail = client.get(f"/invoices/{inv.pk}/").content.decode()
    assert "Linked expenses" in detail


def test_settings_categories(client, make_user, cats):
    admin = make_user(
        perms=[
            "finance.view_expensecategory",
            "finance.add_expensecategory",
            "finance.change_expensecategory",
        ]
    )
    client.force_login(admin)
    assert client.get("/settings/expense-categories/").status_code == 200
    assert (
        client.post(
            "/settings/expense-categories/new/",
            {"name": "Courier", "sort_order": 20, "is_active": "on"},
        ).status_code
        == 302
    )
