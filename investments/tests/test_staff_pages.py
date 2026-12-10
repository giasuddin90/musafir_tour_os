"""Staff investments pages: investor overview, loan balances in grouped queries, investor search."""

import datetime as dt
from decimal import Decimal as D

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from investments import services
from investments.models import Loan

pytestmark = pytest.mark.django_db


def _investor(name, share="10", amount="100000", on=dt.date(2025, 1, 1)):
    investor = services.create_investor({"name": name})
    services.add_investment(
        investor, {"invested_on": on, "amount": amount, "profit_share_percent": share}
    )
    return investor


def _loan(owner, bank, direction="TAKEN", principal="120000", start=dt.date(2026, 6, 1)):
    return services.create_loan(
        {
            "direction": direction,
            "counterparty": "City Bank",
            "principal": principal,
            "annual_interest_percent": D("12"),
            "start_date": start,
            "instalments": 6,
            "account": bank,
        },
        owner,
    )


# ---------------------------------------------------------------- investor overview


def test_investor_overview_splits_capital_and_profit_by_state(now, owner, profit, q3, bank):
    investor = _investor("A", amount="100000")
    services.add_investment(
        investor,
        {"invested_on": dt.date(2025, 2, 1), "amount": "50000", "profit_share_percent": "5"},
    )
    paid_run = services.prepare_distribution(*q3, "Q3 2026", owner)
    services.approve_distribution(paid_run, owner)
    services.mark_distribution_paid(paid_run, bank, dt.date(2026, 10, 15), owner)
    approved_run = services.prepare_distribution(
        dt.date(2026, 4, 1), dt.date(2026, 6, 30), "Q2 2026", owner
    )
    services.approve_distribution(approved_run, owner)
    draft_run = services.prepare_distribution(
        dt.date(2026, 1, 1), dt.date(2026, 3, 31), "Q1 2026", owner
    )
    services.withdraw_investment(investor.investments.last(), dt.date(2026, 11, 24))

    view = services.investor_overview(investor)

    assert view.capital == D("100000.00") and view.active_count == 1
    assert view.withdrawn == D("50000.00")
    assert [run for run, _amount in view.shares] == [paid_run, approved_run, draft_run]
    amounts = {run.pk: amount for run, amount in view.shares}
    assert view.profit_paid == amounts[paid_run.pk] and view.payments == 1
    assert view.pending == amounts[approved_run.pk]
    assert view.draft == amounts[draft_run.pk]


def test_investor_overview_with_nothing_yet(now):
    view = services.investor_overview(services.create_investor({"name": "New"}))
    assert (view.capital, view.withdrawn, view.profit_paid, view.pending, view.draft) == (
        D("0"),
        D("0"),
        D("0"),
        D("0"),
        D("0"),
    )
    assert view.shares == [] and view.investments == [] and view.payments == 0


def test_investor_detail_page_shows_overview(client, now, owner):
    investor = _investor("Anwar Hossain", amount="250000")
    client.force_login(owner)
    response = client.get(reverse("investments:investor-detail", args=[investor.pk]))
    assert response.status_code == 200
    assert response.context["overview"].capital == D("250000.00")
    page = response.content.decode()
    assert "Capital in the business" in page and investor.code in page


def test_investor_detail_needs_permission(client, now, make_user):
    investor = _investor("A")
    client.force_login(make_user(name="No access"))
    assert client.get(reverse("investments:investor-detail", args=[investor.pk])).status_code == 404


# ---------------------------------------------------------------- investor search


def test_investor_list_search_by_name_or_code(client, now, owner):
    anwar = _investor("Anwar Hossain")
    _investor("Rahim Uddin")
    client.force_login(owner)
    url = reverse("investments:investor-list")
    names = [i.name for i, _paid in client.get(url, {"q": "anwar"}).context["rows"]]
    assert names == ["Anwar Hossain"]
    names = [i.name for i, _paid in client.get(url, {"q": anwar.code}).context["rows"]]
    assert names == ["Anwar Hossain"]
    response = client.get(url, {"q": "nobody"})
    assert response.context["rows"] == [] and "No investor matches" in response.content.decode()


# ---------------------------------------------------------------- loan balances


def test_loan_rows_match_per_loan_services(now, owner, bank):
    taken = _loan(owner, bank)
    given = _loan(owner, bank, direction="GIVEN", principal="60000")
    first = taken.schedule.first()
    services.record_instalment(first, dt.date(2026, 7, 1), bank, "", owner)

    rows = services.loan_rows(Loan.objects.all())

    by_pk = {row.loan.pk: row for row in rows}
    for loan in (taken, given):
        assert by_pk[loan.pk].outstanding == services.outstanding(loan)
        assert by_pk[loan.pk].next_due == services.next_due(loan)


def test_loan_rows_closed_loan_has_no_next_instalment(now, owner, bank):
    loan = _loan(owner, bank)
    for instalment in loan.schedule.all():
        services.record_instalment(instalment, dt.date(2026, 7, 1), bank, "", owner)
    (row,) = services.loan_rows(Loan.objects.filter(pk=loan.pk))
    assert row.outstanding == D("0.00") and row.next_due is None


def test_loan_list_query_count_does_not_grow_with_loans(client, now, owner, bank):
    client.force_login(owner)
    url = reverse("investments:loan-list")
    _loan(owner, bank)
    client.get(url)
    with CaptureQueriesContext(connection) as few:
        client.get(url)
    for _ in range(4):
        _loan(owner, bank, direction="GIVEN")
    with CaptureQueriesContext(connection) as many:
        response = client.get(url)
    assert len(many) == len(few)
    assert response.context["owed"] == D("120000.00")
    assert response.context["receivable"] == D("480000.00")


# ---------------------------------------------------------------- pagination


def test_investor_list_is_paginated_in_name_order(client, now, owner, monkeypatch):
    monkeypatch.setattr("investments.views.PAGE_SIZE", 2)
    for name in ("Cyrus", "Anwar", "Badal"):
        _investor(name)
    client.force_login(owner)
    url = reverse("investments:investor-list")
    first = client.get(url)
    assert [i.name for i, _paid in first.context["rows"]] == ["Anwar", "Badal"]
    assert first.context["page_obj"].paginator.count == 3
    second = client.get(url, {"page": 2})
    assert [i.name for i, _paid in second.context["rows"]] == ["Cyrus"]
    assert second.context["capital"] == D("300000.00")


def test_loan_list_is_paginated_newest_first(client, now, owner, bank, monkeypatch):
    monkeypatch.setattr("investments.views.PAGE_SIZE", 2)
    loans = [_loan(owner, bank, start=dt.date(2026, m, 1)) for m in (3, 5, 4)]
    client.force_login(owner)
    url = reverse("investments:loan-list")
    first = client.get(url)
    assert [r.loan for r in first.context["rows"]] == [loans[1], loans[2]]
    assert first.context["owed"] == D("360000.00")
    second = client.get(url, {"page": 2})
    assert [r.loan for r in second.context["rows"]] == [loans[0]]


def test_distribution_list_is_paginated_newest_first(client, now, owner, profit, monkeypatch):
    monkeypatch.setattr("investments.views.PAGE_SIZE", 2)
    _investor("A")
    quarters = [
        (dt.date(2026, 1, 1), dt.date(2026, 3, 31), "Q1 2026"),
        (dt.date(2026, 4, 1), dt.date(2026, 6, 30), "Q2 2026"),
        (dt.date(2026, 7, 1), dt.date(2026, 9, 30), "Q3 2026"),
    ]
    runs = [services.prepare_distribution(*q, owner) for q in quarters]
    client.force_login(owner)
    url = reverse("investments:distribution-list")
    first = client.get(url)
    assert list(first.context["runs"]) == [runs[2], runs[1]]
    assert first.context["runs"][0].distributed == D("100000.00")
    second = client.get(url, {"page": 2})
    assert list(second.context["runs"]) == [runs[0]]
