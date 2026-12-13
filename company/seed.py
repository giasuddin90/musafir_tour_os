"""Company seed: profile, settings and (demo) staff and money accounts."""

from __future__ import annotations

from typing import Any

from company.models import CompanyProfile, CompanySettings

DEMO_USERS = [
    # email, name, role, reports-to email
    ("owner@musafir.test", "Owner Rahman", "Management/Owner", None),
    ("salesmanager@musafir.test", "Nadia Sales Manager", "Sales Manager", "owner@musafir.test"),
    ("exec1@musafir.test", "Karim Executive", "Sales Executive", "salesmanager@musafir.test"),
    ("exec2@musafir.test", "Sumi Executive", "Sales Executive", "salesmanager@musafir.test"),
    ("exec3@musafir.test", "Tanvir Executive", "Sales Executive", "salesmanager@musafir.test"),
    ("operations@musafir.test", "Rafi Operations", "Operations Officer", "owner@musafir.test"),
    ("accounts@musafir.test", "Farhana Accounts", "Accounts Officer", "owner@musafir.test"),
    ("vendors@musafir.test", "Jamal Vendor Manager", "Vendor Manager", "owner@musafir.test"),
    ("hr@musafir.test", "Lima HR", "HR Officer", "owner@musafir.test"),
    ("support@musafir.test", "Rumi Support", "Customer Support", "owner@musafir.test"),
    ("investor@musafir.test", "Investor One", "Investor", None),
]


# SAMPLE company details for the demo: every number, address and contact here is made up.
DEMO_PROFILE = {
    "name": "Musafir Tours",
    "address": "House 12, Road 5, Gulshan-1, Dhaka 1212 (sample address)",
    "phone": "+8801711000000",
    "email": "info@musafir.test",
    "website": "https://musafir.test",
    "trade_licence_no": "TL-SAMPLE-DNCC-012345",
    "iata_code": "IATA-SAMPLE-4231",
    "atab_no": "ATAB-SAMPLE-1234",
}


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Profile and settings always; users and money accounts with --demo."""
    CompanyProfile.load()
    CompanySettings.load()
    if not context["demo"]:
        return
    from core.management.commands.seed_release1 import new_password
    from finance.models import MoneyAccount
    from users.models import StaffProfile, User

    profile = CompanyProfile.load()
    blanks = {k: v for k, v in DEMO_PROFILE.items() if not getattr(profile, k)}
    if blanks:  # seeds only add: fields someone already filled in are left alone
        for field, value in blanks.items():
            setattr(profile, field, value)
        profile.save()

    if not User.objects.filter(email="admin@musafir.test").exists():
        password = new_password()
        admin = User.objects.create_superuser(
            "admin@musafir.test", password, full_name="Super Admin"
        )
        StaffProfile.objects.create(user=admin, designation="Super admin")
        context["passwords"]["admin@musafir.test"] = password
    for email, name, role_name, manager_email in DEMO_USERS:
        if User.objects.filter(email=email).exists():
            continue
        password = new_password()
        user = User.objects.create_user(
            email, password, full_name=name, role=context["roles"][role_name]
        )
        manager = User.objects.filter(email=manager_email).first() if manager_email else None
        StaffProfile.objects.create(user=user, reports_to=manager, designation=role_name)
        context["passwords"][email] = password
    accounts = [
        ("Cash – office", "CASH"),
        ("City Bank current", "BANK"),
        ("bKash merchant", "BKASH"),
    ]
    for name, kind in accounts:
        MoneyAccount.objects.get_or_create(name=name, defaults={"kind": kind})
    stdout.write("Demo staff and money accounts ready.")
