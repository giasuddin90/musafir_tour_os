"""Staff investments pages in the expense page style: figures, filter bar, directory, details + history."""

import datetime as dt
from decimal import Decimal as D

import pytest
from django.urls import reverse

from investments import services

pytestmark = pytest.mark.django_db


def _loan(owner, bank, counterparty="City Bank", direction="TAKEN"):
    return services.create_loan(
        {
            "direction": direction,
            "counterparty": counterparty,
            "principal": "120000",
            "annual_interest_percent": D("12"),
            "start_date": dt.date(2026, 6, 1),
            "instalments": 6,
            "account": bank,
        },
        owner,
    )


def test_investor_list_figures_filter_bar_and_directory(client, now, owner):
    investor = services.create_investor({"name": "Anwar Hossain"})
    client.force_login(owner)
    body = client.get(reverse("investments:investor-list")).content.decode()
    assert "ven-kpis" in body and "ven-filterbar" in body and "ivs-directory" in body
    assert f'data-href="/investors/{investor.pk}/"' in body
    assert f'href="/investors/{investor.pk}/edit/"' in body  # row menu
    assert "Clear all" not in body
    assert (
        "Clear all" in client.get(reverse("investments:investor-list"), {"q": "x"}).content.decode()
    )


def test_investor_detail_details_card_beside_history(client, now, owner):
    investor = services.create_investor({"name": "Anwar Hossain", "phone": "01711000001"})
    services.update_investor(investor, {"name": "Anwar Hossain", "notes": "Founding partner"})
    client.force_login(owner)
    resp = client.get(reverse("investments:investor-detail", args=[investor.pk]))
    body = resp.content.decode()
    assert "ven-profile" in body and "ven-history" in body and "ivs-details" in body
    assert "Founding partner" in body and "{#" not in body
    assert resp.context["history"]  # the edit is in the history
    assert f'href="/investors/{investor.pk}/edit/"' in body


def test_investor_form_in_expense_form_style(client, now, owner):
    investor = services.create_investor({"name": "Anwar Hossain"})
    client.force_login(owner)
    for url in (
        reverse("investments:investor-new"),
        reverse("investments:investor-edit", args=[investor.pk]),
    ):
        body = client.get(url).content.decode()
        assert "ven-form" in body and "ven-sec" in body and "ven-actions" in body


def test_loan_list_search_and_direction_cards(client, now, owner, bank):
    city = _loan(owner, bank)
    _loan(owner, bank, counterparty="Rahim Traders", direction="GIVEN")
    client.force_login(owner)
    url = reverse("investments:loan-list")
    resp = client.get(url, {"q": "rahim"})
    assert [r.loan.counterparty for r in resp.context["rows"]] == ["Rahim Traders"]
    assert resp.context["filtered"] is True and "Clear all" in resp.content.decode()
    assert [r.loan for r in client.get(url, {"q": city.number}).context["rows"]] == [city]

    body = client.get(url).content.decode()
    assert "ven-filterbar" in body and "ivs-directory" in body and "Clear all" not in body
    assert 'href="?direction=TAKEN"' in body  # the card filters
    body = client.get(url, {"direction": "TAKEN"}).content.decode()
    assert f'href="{url}" aria-current="true"' in body  # a second click clears it


def test_loan_detail_details_history_and_overdue(client, owner, bank, time_machine):
    time_machine.move_to("2026-11-24 10:00 +06:00", tick=False)
    loan = _loan(owner, bank)
    client.force_login(owner)
    resp = client.get(reverse("investments:loan-detail", args=[loan.pk]))
    body = resp.content.decode()
    assert resp.context["overdue"] is True  # first instalment was due 1 Jul
    assert "ven-profile" in body and "ven-history" in body and "Overdue since" in body
    assert 'href="#pay-h"' in body and 'id="pay-h"' in body


def test_distribution_pages_in_expense_style(client, now, owner, profit, q3):
    services.create_investor({"name": "Anwar Hossain"})
    run = services.prepare_distribution(*q3, "Q3 2026", owner)
    client.force_login(owner)
    body = client.get(reverse("investments:distribution-list")).content.decode()
    assert "ivs-directory" in body and f'data-href="/investors/distributions/{run.pk}/"' in body
    resp = client.get(reverse("investments:distribution-detail", args=[run.pk]))
    body = resp.content.decode()
    assert "ven-profile" in body and "ven-history" in body and "Approve and publish" in body


def test_loan_schedule_pages_by_ten_and_opens_on_the_next_due(client, owner, bank, time_machine):
    time_machine.move_to("2026-11-24 10:00 +06:00", tick=False)
    loan = services.create_loan(
        {
            "direction": "TAKEN",
            "counterparty": "City Bank",
            "principal": "240000",
            "annual_interest_percent": D("12"),
            "start_date": dt.date(2026, 6, 1),
            "instalments": 24,
            "account": bank,
        },
        owner,
    )
    url = reverse("investments:loan-detail", args=[loan.pk])
    client.force_login(owner)
    first = client.get(url)
    page = first.context["schedule_page"]
    assert page.number == 1 and len(page) == 10 and page.paginator.num_pages == 3
    assert "24 instalments" in first.content.decode()  # the count is the whole schedule
    assert "?page=2#schedule" in first.content.decode()
    # Ten instalments paid: the next due is #11, so the page opens on page 2.
    for _ in range(10):
        services.record_instalment(services.next_due(loan), dt.date(2026, 11, 24), bank, "", owner)
    assert client.get(url).context["schedule_page"].number == 2
    assert client.get(url, {"page": "3"}).context["schedule_page"].number == 3


def test_distribution_shares_page_by_ten(client, now, owner, profit, q3):
    for n in range(11):
        investor = services.create_investor({"name": f"Investor {n:02d}"})
        services.add_investment(
            investor,
            {"invested_on": dt.date(2026, 1, 1), "amount": "100000", "profit_share_percent": "5"},
            owner,
        )
    run = services.prepare_distribution(*q3, "Q3 2026", owner)
    client.force_login(owner)
    resp = client.get(reverse("investments:distribution-detail", args=[run.pk]))
    rows = resp.context["rows_page"]
    assert len(rows) == 10 and rows.has_next() and "?page=2#shares" in resp.content.decode()
    assert len(client.get(resp.request["PATH_INFO"], {"page": "2"}).context["rows_page"]) >= 1


def test_investor_investments_page_by_ten(client, now, owner):
    investor = services.create_investor({"name": "Anwar Hossain"})
    for _ in range(11):
        services.add_investment(
            investor,
            {"invested_on": dt.date(2026, 1, 1), "amount": "1000", "profit_share_percent": "1"},
            owner,
        )
    client.force_login(owner)
    url = reverse("investments:investor-detail", args=[investor.pk])
    resp = client.get(url)
    assert len(resp.context["investments_page"]) == 10
    assert "?inv_page=2#investments" in resp.content.decode()
    assert len(client.get(url, {"inv_page": "2"}).context["investments_page"]) == 1
