"""Expense list: figure cards, receipt filter, deleted view and the filter bar."""

import datetime as dt
from decimal import Decimal as D

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from finance.models import Expense
from finance.services import delete_expense, expense_summary, record_expense

pytestmark = pytest.mark.django_db
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50
LIST = "/accounts/expenses/"


def _expense(user, cats, bank, amount, when=None, receipt=False, payee=""):
    """Record one expense through the service, optionally with a receipt."""
    upload = SimpleUploadedFile("r.png", PNG, content_type="image/png") if receipt else None
    return record_expense(
        {
            "spent_on": when or timezone.localdate(),
            "category": cats["Office rent"],
            "amount": amount,
            "paid_from": bank,
            "payee": payee,
        },
        upload,
        user,
    )


def test_summary_month_missing_receipts_and_deleted(accountant, cats, bank):
    today = timezone.localdate()
    last_month = today.replace(day=1) - dt.timedelta(days=1)
    _expense(accountant, cats, bank, "1000", receipt=True)
    _expense(accountant, cats, bank, "250.50")
    _expense(accountant, cats, bank, "400", when=last_month)
    gone = _expense(accountant, cats, bank, "999")
    delete_expense(gone, accountant)

    filtered = Expense.objects.visible_to(accountant).filter(amount__gte=400)
    s = expense_summary(accountant, filtered, today)

    assert s["month_total"] == D("1250.50") and s["month_count"] == 2
    assert s["missing_receipt_count"] == 2 and s["missing_receipt_total"] == D("650.50")
    assert s["filtered_total"] == D("1400.00") and s["filtered_count"] == 2
    assert s["active_count"] == 3 and s["deleted_count"] == 1


def test_summary_is_zero_with_no_expenses(accountant):
    s = expense_summary(accountant, Expense.objects.none(), timezone.localdate())
    assert s["month_total"] == D("0.00") and s["month_count"] == 0
    assert s["missing_receipt_total"] == D("0.00") and s["filtered_total"] == D("0.00")


def test_receipt_missing_filter_and_filter_bar(client, accountant, cats, bank):
    _expense(accountant, cats, bank, "1000", receipt=True, payee="Rahim Properties")
    bare = _expense(accountant, cats, bank, "300", payee="Karim Stationery")
    client.force_login(accountant)

    resp = client.get(LIST, {"receipt": "missing", "category": cats["Office rent"].pk})
    assert resp.status_code == 200
    assert [e.pk for e in resp.context["page_obj"]] == [bare.pk]
    assert resp.context["filtered"] is True
    body = resp.content.decode()
    # Vendor-style filter bar: visible fields, one tinted Clear all, no chips.
    assert "ven-filterbar" in body and "mf-chips" not in body
    assert 'id="f-receipt" name="receipt" value="missing" checked' in body
    assert f'<option value="{cats["Office rent"].pk}" selected>' in body
    assert 'class="btn btn-soft-primary" href="/accounts/expenses/"' in body
    # The "Without receipt" card is on, so a second click clears it.
    assert 'data-kpi="receipt" href="/accounts/expenses/" aria-current="true"' in body


def test_no_clear_all_without_filters_and_month_card(client, accountant, cats, bank):
    _expense(accountant, cats, bank, "100")
    client.force_login(accountant)
    resp = client.get(LIST)
    assert resp.context["filtered"] is False and resp.context["month_on"] is False
    assert "Clear all" not in resp.content.decode()

    today = timezone.localdate()
    resp = client.get(LIST, {"start": today.replace(day=1).isoformat(), "end": today.isoformat()})
    assert resp.context["month_on"] is True
    assert 'data-kpi="month" href="/accounts/expenses/" aria-current="true"' in (
        resp.content.decode()
    )


def test_tabs_show_counts_and_deleted_tab(client, accountant, cats, bank):
    keep = _expense(accountant, cats, bank, "100")
    gone = _expense(accountant, cats, bank, "200")
    delete_expense(gone, accountant)
    client.force_login(accountant)

    active = client.get(LIST)
    assert [e.pk for e in active.context["page_obj"]] == [keep.pk]
    assert active.context["summary"]["deleted_count"] == 1

    deleted = client.get(LIST, {"deleted": "1"})
    assert [e.pk for e in deleted.context["page_obj"]] == [gone.pk]
    body = deleted.content.decode()
    assert 'data-kpi="deleted" href="/accounts/expenses/" aria-current="true"' in body
    assert '<option value="1" selected>' in body


def test_empty_states(client, accountant, cats, bank):
    client.force_login(accountant)
    body = client.get(LIST).content.decode()
    assert "No expenses yet" in body

    _expense(accountant, cats, bank, "100")
    body = client.get(LIST, {"q": "nothing-like-this"}).content.decode()
    assert "No expenses match these filters" in body
    assert "No expenses yet" not in body


def test_detail_history_lists_only_edit_changes(client, accountant, cats, bank):
    from finance.services import update_expense

    e = _expense(accountant, cats, bank, "100", payee="Old payee")
    update_expense(e, {"payee": "New payee"}, accountant)
    client.force_login(accountant)
    history = client.get(f"{LIST}{e.pk}/").context["history"]
    edit, create = history[0], history[-1]
    assert "Payee: Old payee → New payee" in edit["text"]
    assert create["text"] == ""


def test_rows_in_directory_style(client, accountant, cats, bank):
    with_receipt = _expense(accountant, cats, bank, "1000", receipt=True, payee="Rahim Properties")
    bare = _expense(accountant, cats, bank, "300")
    client.force_login(accountant)
    body = client.get(LIST).content.decode()
    assert "ven-directory--links exp-directory" in body and 'data-module="row-link"' in body
    assert f'<tr data-href="{LIST}{bare.pk}/">' in body
    assert "Receipt attached" in body and "No receipt" in body and "Rahim Properties" in body
    # Row menu: open, edit, and the receipt only where one is attached.
    assert f"{LIST}{with_receipt.pk}/receipt/" in body
    assert f"{LIST}{bare.pk}/receipt/" not in body
    assert f"{LIST}{bare.pk}/edit/" in body
    assert "Showing 1–2 of 2 expenses" in body
