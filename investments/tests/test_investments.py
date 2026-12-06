"""Story 10 acceptance scenarios: profit shares, loss periods, loans, due alerts and the investor portal."""

import datetime as dt
from decimal import Decimal as D

import pytest
from django.urls import reverse

from core.exceptions import DomainError
from investments import services
from investments.models import LoanInstalment

pytestmark = pytest.mark.django_db


def _investor(name, share, on=dt.date(2025, 1, 1), amount="1000000", user=None):
    investor = services.create_investor({"name": name, "user": user})
    services.add_investment(
        investor, {"invested_on": on, "amount": amount, "profit_share_percent": share}
    )
    return investor


# ---------------------------------------------------------------- US10-1: 60 / 40


def test_sixty_forty_split_of_one_million(now, owner, profit, q3):
    a, b = _investor("A", "60"), _investor("B", "40")
    run = services.prepare_distribution(*q3, "Q3 2026", owner)
    shares = {d.investor.name: d.amount for d in run.distributions.select_related("investor")}
    assert shares == {"A": D("600000.00"), "B": D("400000.00")}
    assert run.net_profit == D("1000000.00") and a.code == "IVR-001" and b.code == "IVR-002"


def test_loss_gives_nothing_unless_agreement_shares_losses(now, owner, profit, q3):
    profit["value"] = D("-200000")
    plain = _investor("Plain", "10")
    sharer = services.create_investor({"name": "Sharer"})
    services.add_investment(
        sharer,
        {
            "invested_on": dt.date(2025, 1, 1),
            "amount": "500000",
            "profit_share_percent": "10",
            "shares_losses": True,
        },
    )
    run = services.prepare_distribution(*q3, "Q3 2026", owner)
    shares = {d.investor_id: d.amount for d in run.distributions.all()}
    assert shares[plain.pk] == D("0.00") and shares[sharer.pk] == D("-20000.00")


def test_capital_invested_mid_period_is_pro_rata(now, owner, profit, q3):
    late = _investor("Late", "10", on=dt.date(2026, 8, 16))  # 46 of 92 days
    run = services.prepare_distribution(*q3, "Q3 2026", owner)
    share = run.distributions.get(investor=late)
    assert (share.days_invested, share.period_days, share.amount) == (46, 92, D("50000.00"))


def test_run_workflow_and_rules(now, owner, profit, q3, bank):
    _investor("A", "60")
    with pytest.raises(DomainError):
        services.prepare_distribution(
            dt.date(2026, 10, 1), dt.date(2026, 12, 31), "Q4", owner
        )  # not over yet
    run = services.prepare_distribution(*q3, "Q3 2026", owner)
    profit["value"] = D("500000")
    run = services.prepare_distribution(*q3, "Q3 2026", owner)  # draft recalculates
    assert run.total() == D("300000.00")
    services.approve_distribution(run, owner)
    with pytest.raises(DomainError):
        services.prepare_distribution(*q3, "Q3 2026", owner)
    with pytest.raises(DomainError):
        services.prepare_distribution(dt.date(2026, 9, 1), dt.date(2026, 10, 31), "Overlap", owner)
    services.mark_distribution_paid(run, bank, dt.date(2026, 10, 15), owner)
    assert run.status == "PAID"


# ---------------------------------------------------------------- US10-2/3: loans


def test_loan_schedule_instalment_interest_expense_and_balance(now, owner, bank):
    from finance.models import Expense

    loan = services.create_loan(
        {
            "direction": "TAKEN",
            "counterparty": "City Bank",
            "principal": "1200000",
            "annual_interest_percent": "12",
            "start_date": dt.date(2026, 6, 1),
            "instalments": 12,
            "account": bank,
        },
        owner,
    )
    schedule = list(loan.schedule.all())
    assert len(schedule) == 12 and schedule[0].due_date == dt.date(2026, 7, 1)
    assert sum(i.principal_part for i in schedule) == D("1200000.00")
    assert schedule[0].interest_part == D("12000.00")  # 1% of 12 lakh in month one
    with pytest.raises(DomainError):
        services.record_instalment(
            schedule[1], dt.date(2026, 7, 1), bank, "", owner
        )  # must go in order
    services.record_instalment(schedule[0], dt.date(2026, 7, 1), bank, "TRX1", owner)
    assert services.outstanding(loan) == D("1200000.00") - schedule[0].principal_part
    expense = Expense.objects.get()
    assert expense.amount == D("12000.00") and expense.category.name == "Loan interest"
    assert services.next_due(loan).number == 2


def test_loan_given_interest_is_not_an_expense_and_closes(now, owner, bank):
    from finance.models import Expense

    loan = services.create_loan(
        {
            "direction": "GIVEN",
            "counterparty": "Staff member",
            "principal": "30000",
            "annual_interest_percent": "0",
            "start_date": dt.date(2026, 9, 1),
            "instalments": 2,
            "account": bank,
        },
        owner,
    )
    for inst in loan.schedule.all():
        services.record_instalment(inst, dt.date(2026, 11, 1), bank, "", owner)
    loan.refresh_from_db()
    assert (
        loan.status == "CLOSED" and services.outstanding(loan) == 0 and not Expense.objects.exists()
    )


def test_due_alert_goes_to_loan_managers_once(now, owner, bank):
    from core.models import Notification

    services.create_loan(
        {
            "direction": "TAKEN",
            "counterparty": "Bank",
            "principal": "100000",
            "start_date": dt.date(2026, 10, 26),
            "first_due_date": dt.date(2026, 11, 26),
            "instalments": 4,
            "account": bank,
        },
        owner,
    )
    assert services.alert_loan_dues() == 1
    assert Notification.objects.filter(user=owner, kind="LOAN_INSTALMENT_DUE").exists()
    assert services.alert_loan_dues() == 0
    assert LoanInstalment.objects.count() == 4


# ---------------------------------------------------------------- US10-4: portal


def test_investor_sees_only_own_published_data(
    client, now, owner, profit, q3, portal_user, make_user
):
    me = _investor("Anwar Hossain", "6", user=portal_user)
    other_user = make_user(name="Other")
    other = _investor("Selina", "4", user=other_user)
    run = services.prepare_distribution(*q3, "Q3 2026", owner)
    client.force_login(portal_user)
    assert client.get("/")["Location"] == reverse("investments:portal")
    page = client.get(reverse("investments:portal")).content.decode()
    assert "Your investment" in page and "Anwar Hossain" in page and "Selina" not in page
    assert "Q3 2026" not in page  # draft is not published
    assert client.get(reverse("investments:portal-statement", args=[run.pk])).status_code == 404
    services.approve_distribution(run, owner)
    page = client.get(reverse("investments:portal")).content.decode()
    assert "Q3 2026 statement" in page and "৳60,000" in page
    statement = client.get(reverse("investments:portal-statement", args=[run.pk])).content.decode()
    assert "Anwar Hossain" in statement and "Selina" not in statement and "৳60,000.00" in statement
    for name in (
        "investments:investor-list",
        "investments:loan-list",
        "investments:distribution-list",
    ):
        assert client.get(reverse(name)).status_code == 404
    assert client.get(reverse("investments:statement", args=[other.pk, run.pk])).status_code == 404
    assert client.get(reverse("sales:invoice-list")).status_code == 404
    assert me.user == portal_user


def test_portal_sign_in_cannot_have_staff_access(now, make_user):
    staff = make_user(perms=["sales.view_invoice"])
    with pytest.raises(DomainError) as err:
        services.create_investor({"name": "X", "user": staff})
    assert err.value.code == "PORTAL_USER_HAS_ACCESS"


def test_management_pages_and_loans_report(client, now, owner, profit, q3, bank):
    investor = _investor("A", "60")
    run = services.prepare_distribution(*q3, "Q3 2026", owner)
    loan = services.create_loan(
        {
            "direction": "TAKEN",
            "counterparty": "City Bank",
            "principal": "120000",
            "start_date": dt.date(2026, 6, 1),
            "instalments": 6,
            "account": bank,
        },
        owner,
    )
    client.force_login(owner)
    for url in (
        reverse("investments:investor-list"),
        reverse("investments:investor-detail", args=[investor.pk]),
        reverse("investments:distribution-list"),
        reverse("investments:distribution-detail", args=[run.pk]),
        reverse("investments:statement", args=[investor.pk, run.pk]),
        reverse("investments:loan-list"),
        reverse("investments:loan-detail", args=[loan.pk]),
        reverse("reports:report", args=["loans"]),
    ):
        assert client.get(url).status_code == 200, url
    client.post(reverse("investments:distribution-detail", args=[run.pk]), {"action": "approve"})
    run.refresh_from_db()
    assert run.status == "APPROVED"
    first = loan.schedule.first()
    client.post(
        reverse("investments:loan-detail", args=[loan.pk]),
        {"instalment": first.pk, "paid_on": "2026-07-01", "account": bank.pk},
    )
    first.refresh_from_db()
    assert first.is_paid
