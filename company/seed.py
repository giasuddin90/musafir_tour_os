"""Company seed: profile, settings and (demo) branches, staff and money accounts."""

from __future__ import annotations

from typing import Any

from company.models import Branch, CompanyProfile, CompanySettings

DEMO_USERS = [
    # email, name, role, branch code, reports-to email
    ("owner@musafir.test", "Owner Rahman", "Management/Owner", "DHK", None),
    (
        "salesmanager@musafir.test",
        "Nadia Sales Manager",
        "Sales Manager",
        "DHK",
        "owner@musafir.test",
    ),
    (
        "exec1@musafir.test",
        "Karim Executive",
        "Sales Executive",
        "DHK",
        "salesmanager@musafir.test",
    ),
    ("exec2@musafir.test", "Sumi Executive", "Sales Executive", "DHK", "salesmanager@musafir.test"),
    (
        "exec3@musafir.test",
        "Tanvir Executive",
        "Sales Executive",
        "CTG",
        "salesmanager@musafir.test",
    ),
    (
        "operations@musafir.test",
        "Rafi Operations",
        "Operations Officer",
        "DHK",
        "owner@musafir.test",
    ),
    ("accounts@musafir.test", "Farhana Accounts", "Accounts Officer", "DHK", "owner@musafir.test"),
    ("vendors@musafir.test", "Jamal Vendor Manager", "Vendor Manager", "DHK", "owner@musafir.test"),
    ("hr@musafir.test", "Lima HR", "HR Officer", "DHK", "owner@musafir.test"),
    ("support@musafir.test", "Rumi Support", "Customer Support", "CTG", "owner@musafir.test"),
    ("investor@musafir.test", "Investor One", "Investor", "DHK", None),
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
DEMO_BRANCHES = {
    "DHK": {
        "name": "Dhaka (Gulshan)",
        "address": DEMO_PROFILE["address"],
        "phone": "+8801711000001",
        "email": "dhaka@musafir.test",
    },
    "CTG": {
        "name": "Chattogram (Agrabad)",
        "address": "Agrabad C/A, Chattogram (sample address)",
        "phone": "+8801811000001",
        "email": "ctg@musafir.test",
    },
}


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Profile and settings always; branches, users and money accounts with --demo."""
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
    branches = {}
    for code, defaults in DEMO_BRANCHES.items():
        branches[code], _ = Branch.objects.get_or_create(code=code, defaults=defaults)
    dhk, ctg = branches["DHK"], branches["CTG"]
    hours = {d: ["09:30", "19:00"] for d in ["sat", "sun", "mon", "tue", "wed", "thu"]}
    for branch in (dhk, ctg):
        if not branch.working_hours:
            branch.working_hours = hours
            branch.save()

    if not User.objects.filter(email="admin@musafir.test").exists():
        password = new_password()
        admin = User.objects.create_superuser(
            "admin@musafir.test", password, full_name="Super Admin"
        )
        StaffProfile.objects.create(user=admin, branch=dhk, designation="Super admin")
        context["passwords"]["admin@musafir.test"] = password
    for email, name, role_name, code, manager_email in DEMO_USERS:
        if User.objects.filter(email=email).exists():
            continue
        password = new_password()
        user = User.objects.create_user(
            email, password, full_name=name, role=context["roles"][role_name]
        )
        manager = User.objects.filter(email=manager_email).first() if manager_email else None
        StaffProfile.objects.create(
            user=user, branch=branches[code], reports_to=manager, designation=role_name
        )
        context["passwords"][email] = password
    accounts: list[tuple[str, str, Any]] = [
        ("Cash – Dhaka office", "CASH", dhk),
        ("Cash – Chattogram office", "CASH", ctg),
        ("City Bank current", "BANK", None),
        ("bKash merchant", "BKASH", None),
    ]
    for name, kind, account_branch in accounts:
        MoneyAccount.objects.get_or_create(
            name=name, defaults={"kind": kind, "branch": account_branch}
        )
    stdout.write("Demo branches, staff and money accounts ready.")
