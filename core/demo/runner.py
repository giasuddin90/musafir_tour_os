"""Checks before a demo run, and the run itself."""

from __future__ import annotations

import datetime as dt
import random
from collections import Counter
from django.conf import settings

from core.demo import data, invest, money, people, sales, staff
from core.demo.context import DemoContext, Timeline

DEMO_USERS = [
    "owner",
    "salesmanager",
    "exec1",
    "exec2",
    "exec3",
    "operations",
    "accounts",
    "vendors",
    "hr",
]
ACCOUNTS = {
    "cash_DHK": "Cash – Dhaka office",
    "cash_CTG": "Cash – Chattogram office",
    "bank": "City Bank current",
    "bkash": "bKash merchant",
}
LEAVE_TYPES = ["Casual leave", "Sick leave", "Annual leave"]


class DemoSetupError(Exception):
    """The database or settings are not ready for (or not safe for) a demo run."""


def already_loaded() -> bool:
    """True once demo customers exist (deleted ones count too)."""
    from customers.models import Customer

    return Customer.all_objects.filter(email__endswith=f"@{data.DEMO_EMAIL_DOMAIN}").exists()


def check_providers() -> None:
    """Refuse to run unless messages can only go to the console."""
    if settings.MESSAGING_PROVIDER != "console" or settings.SMS_PROVIDER != "console":
        raise DemoSetupError(
            "Set MESSAGING_PROVIDER=console and SMS_PROVIDER=console: the demo must not message "
            "anyone."
        )
    if "smtp" in settings.EMAIL_BACKEND:
        raise DemoSetupError("Unset EMAIL_HOST so e-mail goes to the console during the demo run.")


def build_context(seed: int, start: dt.date, end: dt.date) -> DemoContext:
    """Load the demo company made by `seed_release1 --demo`; refuse if any part is missing."""
    from company.models import Branch
    from crm.models import LossReason
    from finance.models import ExpenseCategory, MoneyAccount
    from hr.models import Employee, LeaveType
    from hr.services import weekend_days
    from users.models import User

    users = {
        u.email.split("@")[0]: u
        for u in User.objects.filter(
            email__in=[f"{name}@musafir.test" for name in DEMO_USERS], is_active=True
        ).select_related("staff_profile__branch")
    }
    branches = {b.code: b for b in Branch.objects.filter(code__in=["DHK", "CTG"])}
    accounts = {
        key: MoneyAccount.objects.filter(name=name, is_active=True).first()
        for key, name in ACCOUNTS.items()
    }
    categories = {c.name: c for c in ExpenseCategory.objects.filter(is_active=True)}
    employees = list(
        Employee.objects.filter(user__email__endswith="@musafir.test")
        .select_related("user", "branch")
        .order_by("code")
    )
    leave_types = {t.name: t for t in LeaveType.objects.filter(name__in=LEAVE_TYPES)}
    loss_reasons = list(LossReason.objects.order_by("sort_order", "name"))
    missing = (
        [f"user {n}@musafir.test" for n in DEMO_USERS if n not in users]
        + [f"branch {c}" for c in ("DHK", "CTG") if c not in branches]
        + [f"money account {ACCOUNTS[k]}" for k, a in accounts.items() if a is None]
        + [f"leave type {n}" for n in LEAVE_TYPES if n not in leave_types]
        + (["demo employees"] if not employees else [])
        + (["loss reasons"] if not loss_reasons else [])
    )
    needed = {row[0] for row in data.MONTHLY_EXPENSES + data.RANDOM_EXPENSES}
    missing += [f"expense category {n}" for n in sorted(needed) if n not in categories]
    if missing:
        raise DemoSetupError(
            "Run `manage.py seed_release1 --demo` first. Missing: " + ", ".join(missing) + "."
        )
    return DemoContext(
        rng=random.Random(seed),
        start=start,
        end=end,
        timeline=Timeline(start, end),
        users=users,
        branches=branches,
        accounts=accounts,
        categories=categories,
        loss_reasons=loss_reasons,
        employees=employees,
        leave_types=leave_types,
        weekend=weekend_days(),
    )


def _vendors(ctx: DemoContext) -> None:
    """Use the demo vendors that exist; create the missing ones (existing ones are not changed)."""
    from vendors.models import Vendor
    from vendors.services import create_vendor

    for key, (name, kind, days) in data.VENDORS.items():
        vendor = Vendor.objects.filter(name=name).order_by("created_at").first()
        if vendor is None:
            vendor = create_vendor(
                {"name": name, "vendor_type": kind, "default_payment_days": days},
                by_user=ctx.users["vendors"],
            )
            ctx.counts["vendors"] += 1
        ctx.vendors[key] = vendor
    _service_list(ctx)


def _service_list(ctx: DemoContext) -> None:
    """The demo price list, so every demo invoice line comes from a service (missing items only)."""
    from sales.seed import ensure_service_list

    ctx.services = ensure_service_list(ctx.vendors)
    _crm_lists(ctx)
    _checklists()


def _crm_lists(ctx: DemoContext) -> None:
    """The demo lead sources and campaign tags (missing rows only)."""
    from crm.seed import ensure_demo_lists

    ctx.sources, ctx.campaign_tags = ensure_demo_lists()


def _checklists() -> None:
    """The sample visa checklists, so demo visa cases load a country checklist (missing only)."""
    from operations.seed import ensure_demo_checklists

    ensure_demo_checklists()


def generate(ctx: DemoContext) -> Counter[str]:
    """Plan the whole period, then play it back day by day. Returns what was made."""
    first = ctx.timeline.moment(ctx.workday_on_or_after(ctx.start), 9)
    ctx.timeline.at(first, ctx.users["vendors"], lambda: _vendors(ctx))
    people.schedule_leads(ctx, sales.raise_invoice)
    money.schedule_expenses(ctx)
    money.schedule_vendor_payments(ctx)
    staff.schedule_staff(ctx)
    invest.schedule_investments(ctx)
    ctx.counts["events"] = ctx.timeline.run()
    return ctx.counts


def model_counts() -> dict[str, int]:
    """Rows per model, to report what a run added."""
    from django.apps import apps

    return {m._meta.label: m._base_manager.count() for m in apps.get_models()}


def quiet_notifications(after_pk: int) -> int:
    """Mark the alerts the demo run raised as read, so nobody's bell fills up with them."""
    from core.models import Notification

    return Notification.objects.filter(pk__gt=after_pk, is_read=False).update(is_read=True)


def last_notification_pk() -> int:
    """The highest notification id before the run."""
    from core.models import Notification

    return Notification.objects.order_by("-pk").values_list("pk", flat=True).first() or 0


def summary_rows(before: dict[str, int], after: dict[str, int]) -> list[tuple[str, int]]:
    """(model, rows added) for every model that grew."""
    return [
        (label, after[label] - before.get(label, 0))
        for label in sorted(after)
        if after[label] > before.get(label, 0)
    ]
