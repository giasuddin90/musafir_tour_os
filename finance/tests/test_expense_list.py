"""Expense list: summary strip, receipt filter, tabs and filter chips."""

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


def test_receipt_missing_filter_and_chips(client, accountant, cats, bank):
    _expense(accountant, cats, bank, "1000", receipt=True, payee="Rahim Properties")
    bare = _expense(accountant, cats, bank, "300", payee="Karim Stationery")
    client.force_login(accountant)

    resp = client.get(LIST, {"receipt": "missing", "category": cats["Office rent"].pk})
    assert resp.status_code == 200
    assert [e.pk for e in resp.context["page_obj"]] == [bare.pk]
    labels = dict(resp.context["active_filters"])
    assert "Without receipt" in labels and "Office rent" in labels
    assert labels["Office rent"] == "?receipt=missing"
    assert labels["Without receipt"] == f"?category={cats['Office rent'].pk}"
    assert resp.context["more_filters"] == 2
    body = resp.content.decode()
    assert "mf-chips__item" in body and "Clear all" in body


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
    assert 'aria-current="page"' in deleted.content.decode()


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
