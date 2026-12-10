"""Investments and loans services (FR-060…FR-063). Rules live here and raise `DomainError`."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Iterable

from django.db import transaction
from django.db.models import OuterRef, Q, QuerySet, Subquery, Sum
from django.utils import timezone

from core.constants import NotificationKind
from core.dates import add_months
from core.exceptions import DomainError
from core.money import ZERO, to_money
from investments.constants import (
    INTEREST_CATEGORY,
    InvestmentStatus,
    LoanDirection,
    LoanStatus,
    RunStatus,
)
from investments.models import (
    DistributionRun,
    Investment,
    Investor,
    Loan,
    LoanInstalment,
    ProfitDistribution,
)


def _next_number(model: Any, field: str, prefix: str, width: int = 3) -> str:
    """`prefix` + the next free sequence number (looked up under a row lock)."""
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
    highest = 0
    for value in (
        model.objects.select_for_update()
        .filter(**{f"{field}__startswith": prefix})
        .values_list(field, flat=True)
    ):
        match = pattern.match(value)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{prefix}{highest + 1:0{width}d}"


# --------------------------------------------------------------------------- investors (FR-060)


@transaction.atomic
def create_investor(data: dict[str, Any], by_user: Any = None) -> Investor:
    """New investor with the next IVR code."""
    _check_portal_user(data.get("user"))
    return Investor.objects.create(
        code=_next_number(Investor, "code", "IVR-"),
        name=data["name"].strip(),
        phone=data.get("phone", ""),
        email=data.get("email", ""),
        address=data.get("address", ""),
        user=data.get("user"),
        notes=data.get("notes", ""),
    )


def _check_portal_user(user: Any, investor: Any = None) -> None:
    """A portal sign-in must be a plain investor login: no staff permissions."""
    if user is None:
        return
    if user.is_superuser or user.is_staff or user.get_all_permissions():
        raise DomainError(
            "PORTAL_USER_HAS_ACCESS",
            "That sign-in already opens staff pages. Use a sign-in with the Investor role only.",
        )
    clash = Investor.objects.filter(user=user)
    if investor is not None:
        clash = clash.exclude(pk=investor.pk)
    if clash.exists():
        raise DomainError("PORTAL_USER_TAKEN", "That sign-in belongs to another investor.")


def update_investor(investor: Investor, data: dict[str, Any]) -> Investor:
    """Edit contact details, portal sign-in and active flag."""
    _check_portal_user(data.get("user"), investor)
    for name in ("name", "phone", "email", "address", "user", "notes", "is_active"):
        if name in data:
            setattr(investor, name, data[name])
    investor.save()
    return investor


@transaction.atomic
def add_investment(investor: Investor, data: dict[str, Any], by_user: Any = None) -> Investment:
    """Record capital received (not income: it never reaches the P&L)."""
    amount = to_money(data.get("amount"))
    share = Decimal(str(data.get("profit_share_percent") or 0))
    if amount <= 0:
        raise DomainError("AMOUNT_INVALID", "The amount must be more than zero.")
    if not (0 < share <= 100):
        raise DomainError("SHARE_INVALID", "The profit share must be between 0 and 100%.")
    invested_on = data.get("invested_on") or timezone.localdate()
    if invested_on > timezone.localdate():
        raise DomainError("DATE_IN_FUTURE", "The investment date cannot be in the future.")
    return Investment.objects.create(
        number=_next_number(Investment, "number", f"IVT-{invested_on.year}-"),
        investor=investor,
        invested_on=invested_on,
        amount=amount,
        profit_share_percent=share,
        shares_losses=bool(data.get("shares_losses")),
        received_into=data.get("received_into"),
        note=data.get("note", ""),
    )


def withdraw_investment(investment: Investment, on: dt.date) -> Investment:
    """Capital returned; the investment stops sharing profit after `on`."""
    if investment.status == InvestmentStatus.WITHDRAWN:
        raise DomainError("ALREADY_WITHDRAWN", "This investment is already withdrawn.")
    if on < investment.invested_on:
        raise DomainError("DATE_INVALID", "Withdrawal cannot be before the investment date.")
    investment.status = InvestmentStatus.WITHDRAWN
    investment.withdrawn_on = on
    investment.save()
    return investment


# --------------------------------------------------------------------------- profit distribution (FR-061)


def quarter_bounds(day: dt.date) -> tuple[dt.date, dt.date, str]:
    """First and last day of `day`'s quarter and its label (e.g. "Q3 2026")."""
    first_month = (day.month - 1) // 3 * 3 + 1
    start = day.replace(month=first_month, day=1)
    end = add_months(start, 3) - dt.timedelta(days=1)
    return start, end, f"Q{(first_month - 1) // 3 + 1} {day.year}"


def previous_quarter(today: dt.date | None = None) -> tuple[dt.date, dt.date, str]:
    """The last finished quarter (the usual period to distribute)."""
    today = today or timezone.localdate()
    start, _end, _label = quarter_bounds(today)
    return quarter_bounds(start - dt.timedelta(days=1))


def _share(
    net: Decimal, investment: Investment, start: dt.date, end: dt.date
) -> tuple[int, int, Decimal]:
    """(days invested, period days, amount) — pro rata for capital in only part of the period."""
    period_days = (end - start).days + 1
    first = max(start, investment.invested_on)
    last = min(end, investment.withdrawn_on or end)
    days = max((last - first).days + 1, 0)
    if days == 0 or (net <= 0 and not investment.shares_losses):
        return days, period_days, ZERO
    amount = net * investment.profit_share_percent / 100 * Decimal(days) / Decimal(period_days)
    return days, period_days, amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@transaction.atomic
def prepare_distribution(start: dt.date, end: dt.date, label: str, by_user: Any) -> DistributionRun:
    """Create (or recalculate while Draft) the period's run from the P&L net profit."""
    from finance.reports import company_net_profit

    if end < start:
        raise DomainError("RANGE_INVALID", "The end date is before the start date.")
    if end > timezone.localdate():
        raise DomainError("PERIOD_NOT_OVER", "Distribute only after the period has ended.")
    overlapping = DistributionRun.objects.filter(
        period_start__lte=end, period_end__gte=start
    ).exclude(period_start=start, period_end=end)
    if overlapping.exists():
        raise DomainError(
            "PERIOD_OVERLAP", "Another distribution already covers part of this period."
        )
    run, _created = DistributionRun.objects.select_for_update().get_or_create(
        period_start=start,
        period_end=end,
        defaults={
            "label": label or f"{start:%d %b} – {end:%d %b %Y}",
            "net_profit": ZERO,
            "created_by": by_user,
        },
    )
    if run.status != RunStatus.DRAFT:
        raise DomainError("RUN_LOCKED", "This distribution is already approved.")
    run.net_profit = to_money(company_net_profit(start, end))
    if label:
        run.label = label
    run.save()
    keep = []
    for investment in (
        Investment.objects.filter(invested_on__lte=end)
        .filter(Q(withdrawn_on__isnull=True) | Q(withdrawn_on__gte=start))
        .select_related("investor")
    ):
        days, period_days, amount = _share(run.net_profit, investment, start, end)
        if days == 0:
            continue
        ProfitDistribution.objects.update_or_create(
            run=run,
            investment=investment,
            defaults={
                "investor": investment.investor,
                "share_percent": investment.profit_share_percent,
                "days_invested": days,
                "period_days": period_days,
                "amount": amount,
            },
        )
        keep.append(investment.pk)
    run.distributions.exclude(investment_id__in=keep).delete()
    return run


def approve_distribution(run: DistributionRun, by_user: Any) -> DistributionRun:
    """Lock the figures; investors can now see the statement."""
    from core.services import notify

    if run.status != RunStatus.DRAFT:
        raise DomainError("RUN_NOT_DRAFT", "Only a draft distribution can be approved.")
    if not run.distributions.exists():
        raise DomainError("RUN_EMPTY", "No investment shares in this period.")
    run.status = RunStatus.APPROVED
    run.approved_by = by_user
    run.approved_at = timezone.now()
    setattr(run, "_audit_action", "APPROVE")
    run.save()
    for investor in Investor.objects.filter(distributions__run=run, user__isnull=False).distinct():
        notify(
            investor.user,
            NotificationKind.INVESTOR_STATEMENT,
            f"Your {run.label} profit statement is ready.",
            f"/investor/statements/{run.pk}/",
        )
    return run


def mark_distribution_paid(
    run: DistributionRun, account: Any, paid_on: dt.date, by_user: Any
) -> DistributionRun:
    """Record that the shares were paid out (not an expense: FR-049)."""
    if run.status != RunStatus.APPROVED:
        raise DomainError("RUN_NOT_APPROVED", "Approve the distribution before marking it paid.")
    if account is None or not account.is_active:
        raise DomainError("ACCOUNT_REQUIRED", "Choose the account the profit was paid from.")
    if paid_on > timezone.localdate():
        raise DomainError("DATE_IN_FUTURE", "The payment date cannot be in the future.")
    run.status = RunStatus.PAID
    run.paid_from = account
    run.paid_on = paid_on
    run.save()
    return run


# --------------------------------------------------------------------------- loans (FR-062, FR-063)


def build_schedule(
    principal: Decimal, annual_percent: Decimal, count: int, first_due: dt.date
) -> list[tuple[dt.date, Decimal, Decimal]]:
    """Monthly equal instalments on a reducing balance: (due date, principal part, interest part)."""
    principal = to_money(principal)
    rate = Decimal(annual_percent) / Decimal(1200)
    if rate:
        factor = (1 + rate) ** count
        payment = principal * rate * factor / (factor - 1)
    else:
        payment = principal / count
    rows = []
    balance = principal
    for i in range(count):
        interest = to_money(balance * rate)
        part = to_money(payment - interest) if i < count - 1 else balance
        balance -= part
        rows.append((add_months(first_due, i), part, interest))
    return rows


@transaction.atomic
def create_loan(data: dict[str, Any], by_user: Any) -> Loan:
    """Record the loan and its schedule."""
    principal = to_money(data.get("principal"))
    if principal <= 0:
        raise DomainError("AMOUNT_INVALID", "The amount must be more than zero.")
    count = int(data.get("instalments") or 0)
    if not 1 <= count <= 360:
        raise DomainError("INSTALMENTS_INVALID", "Between 1 and 360 monthly instalments.")
    start = data["start_date"]
    first_due = data.get("first_due_date") or add_months(start, 1)
    if first_due < start:
        raise DomainError("DATE_INVALID", "The first instalment cannot be before the loan date.")
    branch = data.get("branch") or getattr(by_user, "branch", None)
    if branch is None:
        from company.models import Branch

        branch = Branch.objects.filter(is_active=True).first()
    loan = Loan.objects.create(
        number=_next_number(Loan, "number", f"LN-{start.year}-"),
        direction=data["direction"],
        counterparty=data["counterparty"].strip(),
        principal=principal,
        annual_interest_percent=Decimal(str(data.get("annual_interest_percent") or 0)),
        start_date=start,
        first_due_date=first_due,
        instalments=count,
        account=data["account"],
        branch=branch,
        note=data.get("note", ""),
        created_by=by_user,
    )
    LoanInstalment.objects.bulk_create(
        LoanInstalment(loan=loan, number=i, due_date=due, principal_part=p, interest_part=interest)
        for i, (due, p, interest) in enumerate(
            build_schedule(principal, loan.annual_interest_percent, count, first_due), start=1
        )
    )
    return loan


def outstanding(loan: Loan) -> Decimal:
    """Principal not yet repaid."""
    paid = (
        loan.schedule.filter(paid_on__isnull=False).aggregate(t=Sum("principal_part"))["t"] or ZERO
    )
    return loan.principal - paid


def next_due(loan: Loan) -> LoanInstalment | None:
    """Earliest unpaid instalment."""
    return loan.schedule.filter(paid_on__isnull=True).order_by("number").first()


@dataclass
class LoanRow:
    """A loan with its outstanding principal and next unpaid instalment (loan list)."""

    loan: Loan
    outstanding: Decimal
    next_due: LoanInstalment | None


def with_balances(loans: QuerySet[Loan]) -> QuerySet[Loan]:
    """Annotate repaid principal and the next unpaid instalment's pk; safe to paginate."""
    unpaid = LoanInstalment.objects.filter(loan=OuterRef("pk"), paid_on__isnull=True)
    # Meta.ordering is dropped from a grouped query, so order again.
    return loans.annotate(
        repaid=Sum("schedule__principal_part", filter=Q(schedule__paid_on__isnull=False)),
        next_pk=Subquery(unpaid.order_by("number").values("pk")[:1]),
    ).order_by(*Loan._meta.ordering, "pk")


def balance_rows(loans: Iterable[Any]) -> list[LoanRow]:
    """Rows for loans annotated by `with_balances()` (`repaid`, `next_pk`): one more query."""
    annotated = list(loans)
    nexts = LoanInstalment.objects.in_bulk([loan.next_pk for loan in annotated if loan.next_pk])
    return [
        LoanRow(
            loan=loan,
            outstanding=loan.principal - (loan.repaid or ZERO),
            next_due=nexts.get(loan.next_pk),
        )
        for loan in annotated
    ]


def loan_rows(loans: QuerySet[Loan]) -> list[LoanRow]:
    """`outstanding()` and `next_due()` for many loans in two queries, however many loans."""
    return balance_rows(with_balances(loans))


@transaction.atomic
def record_instalment(
    instalment: LoanInstalment, paid_on: dt.date, account: Any, reference: str, by_user: Any
) -> LoanInstalment:
    """Pay (loan taken) or receive (loan given) the next instalment; taken-loan interest is an expense."""
    from finance.models import ExpenseCategory
    from finance.services import record_expense

    loan = instalment.loan
    if instalment.is_paid:
        raise DomainError("ALREADY_PAID", "This instalment is already recorded.")
    first_open = next_due(loan)
    if first_open is None or first_open.pk != instalment.pk:
        raise DomainError(
            "PAY_IN_ORDER",
            f"Record instalment #{first_open.number} first." if first_open else "Nothing is due.",
        )
    if paid_on > timezone.localdate():
        raise DomainError("DATE_IN_FUTURE", "The payment date cannot be in the future.")
    if paid_on < loan.start_date:
        raise DomainError("DATE_INVALID", "The payment date is before the loan started.")
    if account is None or not account.is_active:
        raise DomainError("ACCOUNT_REQUIRED", "Choose an active money account.")
    if loan.direction == LoanDirection.TAKEN and instalment.interest_part > 0:
        category, _created = ExpenseCategory.objects.get_or_create(name=INTEREST_CATEGORY)
        instalment.interest_expense = record_expense(
            {
                "spent_on": paid_on,
                "category": category,
                "amount": instalment.interest_part,
                "paid_from": account,
                "payee": loan.counterparty,
                "note": f"Interest on {loan.number}, instalment #{instalment.number}.",
                "branch": loan.branch,
            },
            by_user=by_user,
        )
    instalment.paid_on = paid_on
    instalment.paid_account = account
    instalment.reference = (reference or "").strip()[:80]
    instalment.recorded_by = by_user
    instalment.save()
    if next_due(loan) is None:
        loan.status = LoanStatus.CLOSED
        loan.save(update_fields=["status", "updated_at"])
    return instalment


def alert_loan_dues(today: dt.date | None = None, days: int = 3) -> int:
    """Due alerts to everyone who manages loans: instalments due within `days` or overdue."""
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission

    from core.services import notify_many

    today = today or timezone.localdate()
    perm = Permission.objects.get(content_type__app_label="investments", codename="view_loan")
    users = list(
        get_user_model()
        .objects.filter(is_active=True)
        .filter(Q(role__group__permissions=perm) | Q(is_superuser=True))
        .distinct()
    )
    sent = 0
    for inst in LoanInstalment.objects.filter(
        paid_on__isnull=True,
        loan__status=LoanStatus.ACTIVE,
        due_date__lte=today + dt.timedelta(days=days),
    ).select_related("loan"):
        verb = "pay" if inst.loan.direction == LoanDirection.TAKEN else "collect"
        late = " (overdue)" if inst.due_date < today else ""
        sent += notify_many(
            users,
            NotificationKind.LOAN_INSTALMENT_DUE,
            f"{inst.loan.number}: {verb} instalment #{inst.number} of {to_money(inst.amount):,} "
            f"by {inst.due_date:%d %b}{late}.",
            f"/loans/{inst.loan_id}/",
            dedupe_key=f"loan:{inst.pk}",
        )
    return sent


# --------------------------------------------------------------------------- investor portal (FR-061a)


@dataclass
class PortalSummary:
    """Everything the investor's own page shows."""

    investor: Investor
    investments: list[Investment]
    total_invested: Decimal
    profit_paid: Decimal
    payments: int
    last_payment: tuple[Decimal, DistributionRun] | None
    next_statement: dt.date
    next_label: str
    quarters: list[tuple[DistributionRun, Decimal]]


def portal_summary(investor: Investor, today: dt.date | None = None) -> PortalSummary:
    """Own investments and published (approved or paid) distributions only."""
    today = today or timezone.localdate()
    published = (
        DistributionRun.objects.filter(
            status__in=[RunStatus.APPROVED, RunStatus.PAID], distributions__investor=investor
        )
        .distinct()
        .order_by("period_end")
    )
    quarters = []
    for run in published:
        amount = run.distributions.filter(investor=investor).aggregate(t=Sum("amount"))["t"] or ZERO
        quarters.append((run, amount))
    paid = [(amount, run) for run, amount in quarters if run.status == RunStatus.PAID]
    start, end, label = quarter_bounds(today)
    return PortalSummary(
        investor=investor,
        investments=list(investor.investments.order_by("invested_on")),
        total_invested=investor.total_invested(),
        profit_paid=sum((a for a, _r in paid), ZERO),
        payments=len(paid),
        last_payment=paid[-1] if paid else None,
        next_statement=end + dt.timedelta(days=15),
        next_label=f"For {label}",
        quarters=quarters,
    )


@dataclass
class InvestorOverview:
    """What the staff investor page shows: capital by state and every run's share (drafts too)."""

    investments: list[Investment]
    capital: Decimal
    active_count: int
    withdrawn: Decimal
    shares: list[tuple[DistributionRun, Decimal]]
    profit_paid: Decimal
    payments: int
    pending: Decimal
    draft: Decimal


def investor_overview(investor: Investor) -> InvestorOverview:
    """Capital in the business, withdrawn capital, and profit shares paid, approved and in draft."""
    investments = list(investor.investments.select_related("received_into"))
    active = [i for i in investments if i.status == InvestmentStatus.ACTIVE]
    # The filter comes before the annotation, so each run's sum covers this investor only.
    # Meta.ordering is dropped from a grouped query, so order again.
    runs = (
        DistributionRun.objects.filter(distributions__investor=investor)
        .annotate(share=Sum("distributions__amount"))
        .order_by("-period_end")
    )
    shares: list[tuple[DistributionRun, Decimal]] = [(run, run.share) for run in runs]

    def total(status: str) -> Decimal:
        return sum((amount for run, amount in shares if run.status == status), ZERO)

    return InvestorOverview(
        investments=investments,
        capital=sum((i.amount for i in active), ZERO),
        active_count=len(active),
        withdrawn=sum((i.amount for i in investments if i not in active), ZERO),
        shares=shares,
        profit_paid=total(RunStatus.PAID),
        payments=sum(1 for run, _a in shares if run.status == RunStatus.PAID),
        pending=total(RunStatus.APPROVED),
        draft=total(RunStatus.DRAFT),
    )
