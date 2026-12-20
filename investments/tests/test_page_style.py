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
