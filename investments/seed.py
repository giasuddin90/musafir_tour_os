"""Investments seed: the "Loan interest" expense category; with --demo, two investors and a loan."""

from __future__ import annotations

from typing import Any

from investments.constants import INTEREST_CATEGORY


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Category always; demo investors and a bank loan with --demo (once)."""
    import datetime as dt

    from finance.models import ExpenseCategory, MoneyAccount
    from investments import services
    from investments.models import Investor, Loan

    ExpenseCategory.objects.get_or_create(name=INTEREST_CATEGORY, defaults={"sort_order": 50})
    if not context.get("demo") or Investor.objects.exists():
        return
    from users.models import User

    portal = User.objects.filter(email="investor@musafir.test").first()
    if portal is not None and portal.get_all_permissions():
        portal = None
    anwar = services.create_investor(
        {
            "name": "Anwar Hossain",
            "phone": "+8801711223344",
            "email": "investor@musafir.test",
            "user": portal,
        }
    )
    services.add_investment(
        anwar,
        {"invested_on": dt.date(2025, 1, 1), "amount": "3000000", "profit_share_percent": "6"},
    )
    services.add_investment(
        anwar,
        {"invested_on": dt.date(2025, 7, 1), "amount": "2000000", "profit_share_percent": "4"},
    )
    partner = services.create_investor({"name": "Selina Parvin", "phone": "+8801811556677"})
    services.add_investment(
        partner,
        {"invested_on": dt.date(2025, 3, 1), "amount": "1500000", "profit_share_percent": "5"},
    )
    bank = MoneyAccount.objects.filter(kind="BANK", is_active=True).first()
    if bank is not None and not Loan.objects.exists():
        services.create_loan(
            {
                "direction": "TAKEN",
                "counterparty": "City Bank PLC (SME loan)",
                "principal": "1200000",
                "annual_interest_percent": "11",
                "start_date": dt.date(2026, 6, 1),
                "instalments": 24,
                "account": bank,
            },
            None,
        )
    stdout.write("Demo investors and a bank loan ready.")
