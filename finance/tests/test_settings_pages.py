"""Money account and expense category settings pages."""

import pytest

from core.constants import PAGE_SIZE
from finance.models import MoneyAccount
from finance.tests.factories import MoneyAccountFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "kind,icon",
    [("CASH", "cash-stack"), ("BANK", "bank"), ("BKASH", "phone"), ("NAGAD", "phone")],
)
def test_account_kind_icon(kind, icon):
    assert MoneyAccount(kind=kind).kind_icon == icon


def test_card_account_icon():
    assert MoneyAccount(kind="CARD").kind_icon == "credit-card"


def test_account_list_rows(client, superadmin):
    MoneyAccountFactory(name="City Bank current", kind="BANK")
    MoneyAccountFactory(name="Cash – office", kind="CASH", is_active=False)
    client.force_login(superadmin)
    response = client.get("/settings/money-accounts/")
    assert "finance/settings/_account_rows.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert "Cash – office" in html and "Every branch" not in html
    assert "bi-bank" in html
    assert "Add money account" in html
    assert "mf-status--inactive" in html
    assert "Balances aren’t kept here." in html


def test_account_list_without_add_permission_hides_the_button(client, make_user):
    MoneyAccountFactory(name="City Bank current", kind="BANK")
    client.force_login(make_user(perms=["finance.view_moneyaccount"]))
    html = client.get("/settings/money-accounts/").content.decode()
    assert "City Bank current" in html
    assert "Add money account" not in html


def test_empty_account_list(client, superadmin):
    client.force_login(superadmin)
    html = client.get("/settings/money-accounts/").content.decode()
    assert "No money accounts yet." in html


def _expense(user, category, account):
    from django.utils import timezone

    from finance.services import record_expense

    return record_expense(
        {
            "spent_on": timezone.localdate(),
            "category": category,
            "amount": "500",
            "paid_from": account,
            "payee": "",
        },
        None,
        user,
    )


def test_category_list_counts_expenses_but_not_deleted_ones(
    client, superadmin, accountant, cats, bank
):
    from finance.services import delete_expense

    rent = cats["Office rent"]
    _expense(accountant, rent, bank)
    _expense(accountant, rent, bank)
    delete_expense(_expense(accountant, rent, bank), accountant)
    client.force_login(superadmin)
    response = client.get("/settings/expense-categories/")
    assert "finance/settings/_category_rows.html" in [t.name for t in response.templates]
    rows = response.context["rows"]
    # By order, despite the GROUP BY; the list pages at PAGE_SIZE.
    assert [row["obj"].name for row in rows] == list(cats)[:PAGE_SIZE]
    counts = {row["obj"].name: row["obj"].expense_count for row in rows}
    assert counts["Office rent"] == 2
    assert counts["Utilities"] == 0
    html = response.content.decode()
    assert "Used by 2 expenses" in html
    assert "Not used yet" in html
    assert "Add category" in html


def test_category_list_query_count_does_not_grow(
    client, superadmin, django_assert_max_num_queries, cats
):
    client.force_login(superadmin)
    client.get("/settings/expense-categories/")
    with django_assert_max_num_queries(12):
        client.get("/settings/expense-categories/")


def test_account_form_wording(client, superadmin):
    client.force_login(superadmin)
    response = client.get("/settings/money-accounts/new/")
    assert "finance/settings/_account_fields.html" in [t.name for t in response.templates]
    form = response.context["form"]
    assert "branch" not in form.fields
    assert form.fields["is_active"].label == "Active"
    html = response.content.decode()
    assert "Kind must match the payment method" in html
    assert "Add money account" in html


def test_category_form_wording(client, superadmin, cats):
    client.force_login(superadmin)
    response = client.get(f"/settings/expense-categories/{cats['Utilities'].pk}/")
    assert "finance/settings/_category_fields.html" in [t.name for t in response.templates]
    assert response.context["form"].fields["sort_order"].label == "Order"
    html = response.content.decode()
    assert "can’t be deleted" in html
    assert "Save changes" in html


def test_account_form_error_summary_links_to_the_field(client, superadmin):
    client.force_login(superadmin)
    response = client.post("/settings/money-accounts/new/", {"name": "", "kind": "CASH"})
    assert response.status_code == 200
    html = response.content.decode()
    assert "Fix these fields, then save again:" in html
    assert 'href="#id_name"' in html
