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
    screen = client.get("/accounts/expense-report/")
    assert screen.status_code == 200
    # Pie by category and the 12-month columns, drawn by the chart module from json_script.
    assert screen.context["category_chart"]["labels"] == ["Office rent"]
    assert len(screen.context["months_chart"]["labels"]) == 12
    year = client.get("/accounts/expense-report/", {"start": "2026-01-01", "end": "2026-12-31"})
    assert year.context["months_chart"]["marked"] == [True] * 12
    assert b'id="exp-cat-data"' in screen.content and b'id="exp-months-data"' in screen.content
    printed = client.get("/accounts/expense-report/print/")
    assert printed.status_code == 200 and b'data-module="chart"' not in printed.content
    csv_response = client.get("/accounts/expense-report/?format=csv")
    body = b"".join(csv_response.streaming_content).decode("utf-8")
    assert body.startswith("﻿") and "Office rent" in body and "Period" in body.splitlines()[1]
    assert AuditEntry.objects.filter(action="EXPORT").exists()
    assert client.get("/accounts/profit-loss/").status_code == 200
    assert client.get("/accounts/profit-loss/print/").status_code == 200
    assert client.get("/accounts/profit-loss/?format=csv").status_code == 200
    rows = client.get(f"/accounts/profit-loss/rows/?figure=expenses&key={cats['Office rent'].pk}")
    assert rows.status_code == 200 and b"6,000.00" in rows.content


def test_report_rows_page_by_ten_on_screen(client, accountant, cats, bank):
    from finance.services import record_expense

    for _ in range(11):
        record_expense(
            {"category": cats["Office rent"], "amount": "100", "paid_from": bank}, None, accountant
        )
    client.force_login(accountant)
    screen = client.get("/accounts/expense-report/")
    assert len(screen.context["page_obj"]) == 10 and screen.context["page_obj"].has_next()
    # The pager lands back on the expenses table, not the top of the page.
    assert b'id="expenses"' in screen.content and b"?page=2#expenses" in screen.content
    # The print view keeps fifty a page, so one sheet holds more.
    assert len(client.get("/accounts/expense-report/print/").context["page_obj"]) == 11
    rows = client.get(f"/accounts/profit-loss/rows/?figure=expenses&key={cats['Office rent'].pk}")
    assert len(rows.context["page_obj"]) == 10 and rows.context["page_obj"].has_next()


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


def test_expense_report_filter_bar(client, accountant, cats, bank):
    """Vendor-style filter bar: presets, visible fields, Clear all only when filtered."""
    client.force_login(accountant)
    resp = client.get("/accounts/expense-report/")
    body = resp.content.decode()
    assert resp.context["filtered"] is False
    assert "ven-filterbar" in body and "ven-kpis" in body and "Clear all" not in body
    assert 'aria-current="page"' in body  # "This month" preset is the default period

    pk = cats["Office rent"].pk
    resp = client.get("/accounts/expense-report/", {"category": pk})
    body = resp.content.decode()
    assert resp.context["filtered"] is True
    assert f'<option value="{pk}" selected>' in body
    assert 'class="btn btn-soft-primary" href="/accounts/expense-report/"' in body


def test_expense_detail_and_edit_in_service_page_style(client, accountant, cats, bank):
    """Detail: facts card beside history, Edit as the one action. Edit: two-step delete."""
    from finance.services import delete_expense, record_expense

    e = record_expense(
        {"category": cats["Office rent"], "amount": "6000", "paid_from": bank}, None, accountant
    )
    client.force_login(accountant)
    body = client.get(f"/accounts/expenses/{e.pk}/").content.decode()
    assert "ven-profile" in body and "ven-history" in body
    assert "ven-kpi" not in body  # every detail lives in the details card
    assert "ven-details exp-details" in body and "{#" not in body
    assert '<span class="exp-val exp-val--danger">No receipt attached</span>' in body
    assert "Not linked to a booking" in body
    assert f'href="/accounts/expenses/{e.pk}/edit/"' in body
    assert "/delete/" not in body  # delete lives on the edit page now

    body = client.get(f"/accounts/expenses/{e.pk}/edit/").content.decode()
    assert "ven-sec" in body and "ven-delete__confirm" in body
    assert f'action="/accounts/expenses/{e.pk}/delete/"' in body
    assert "Add another after saving" not in body
    assert "Add another after saving" in client.get("/accounts/expenses/new/").content.decode()

    delete_expense(e, accountant)
    body = client.get(f"/accounts/expenses/{e.pk}/").content.decode()
    assert "Restore expense" in body and f"/accounts/expenses/{e.pk}/edit/" not in body


def test_expense_print_page(client, accountant, make_user, cats, bank):
    """The expense page links to a voucher print page in the invoice print layout."""
    from finance.services import delete_expense, record_expense

    e = record_expense(
        {"category": cats["Office rent"], "amount": "6000", "paid_from": bank, "payee": "Landlord"},
        None,
        accountant,
    )
    client.force_login(accountant)
    url = f"/accounts/expenses/{e.pk}/print/"
    assert f'href="{url}"' in client.get(f"/accounts/expenses/{e.pk}/").content.decode()
    resp = client.get(url)
    assert resp.status_code == 200
    assert "finance/print/expense.html" in [t.name for t in resp.templates]
    body = resp.content.decode()
    assert "Expense voucher" in body and e.number in body and "Landlord" in body
    assert "print-body" in body and 'data-module="print"' in body
    assert f'href="/accounts/expenses/{e.pk}/"' in body  # back to the expense

    delete_expense(e, accountant)
    assert "Deleted on" in client.get(url).content.decode()

    client.force_login(make_user(perms=["sales.view_invoice"]))
    assert client.get(url).status_code == 404
