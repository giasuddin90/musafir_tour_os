"""Standard reports (FR-069). Each report reads live, permission-scoped data and returns a `Result`.

Every report takes the same `Filters` (FR-070: date range, branch, service, employee); a report ignores the
filters it cannot apply and says so in `Result.ignored`.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Max, Min, Q, Sum
from django.utils import timezone

from core import features
from core.constants import ServiceType
from core.money import ZERO, format_bdt, to_money

DEC = DecimalField(max_digits=14, decimal_places=2)
SERVICE_LABELS = dict(ServiceType.choices)


@dataclass
class Filters:
    """What the user picked; `branch` / `employee` are model instances or None."""

    start: dt.date
    end: dt.date
    branch: Any = None
    service: str = ""
    employee: Any = None
    label: str = ""


@dataclass
class Column:
    """A table column; `kind` is text, money, num, pct or date."""

    label: str
    kind: str = "text"


@dataclass
class Row:
    """Raw cell values plus an optional drill-down link."""

    cells: list[Any]
    url: str = ""


@dataclass
class Result:
    """A computed report."""

    columns: list[Column]
    rows: list[Row]
    total: list[Any] | None = None
    tiles: list[tuple[str, Any, str]] = field(default_factory=list)
    chart_title: str = ""
    bar_col: int = 1
    notes: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)


@dataclass
class ReportDef:
    """A report in the list."""

    key: str
    name: str
    desc: str
    perms: tuple[str, ...]
    periodic: bool
    build: Callable[[Any, Filters], Result]
    filters: tuple[str, ...] = ("branch", "service", "employee")
    # Sidebar items (features.json keys) the report reads from: it hides while any is off.
    pages: tuple[str, ...] = ()

    def allowed(self, user: Any) -> bool:
        """The user holds every permission the report needs, and its pages are live."""
        return all(features.is_on(p) for p in self.pages) and all(
            user.has_perm(p) for p in self.perms
        )


def fmt(value: Any, kind: str) -> str:
    """Display text for a cell."""
    if value is None or value == "":
        return "—"
    if kind == "money":
        return format_bdt(value, 0)
    if kind == "pct":
        return f"{Decimal(value):.1f}%"
    if kind == "num":
        return f"{int(value):,}"
    if kind == "date":
        return value.strftime("%d %b %Y") if hasattr(value, "strftime") else str(value)
    return str(value)


def pct(part: Any, whole: Any) -> Decimal | None:
    """Percentage rounded to one decimal, None without a base."""
    if not whole:
        return None
    return (Decimal(part) * 100 / Decimal(whole)).quantize(Decimal("0.1"))


def _qs(**params: Any) -> str:
    return urlencode({k: v for k, v in params.items() if v not in (None, "")})


def _sum(rows: list[Row], index: int) -> Any:
    values = [r.cells[index] for r in rows if isinstance(r.cells[index], (int, Decimal))]
    return sum(values, ZERO if any(isinstance(v, Decimal) for v in values) else 0)


# --------------------------------------------------------------------------- sales scope


def _invoices(user: Any, f: Filters) -> Any:
    from sales.constants import InvoiceState
    from sales.models import Invoice

    qs = Invoice.objects.visible_to(user).filter(state=InvoiceState.CONFIRMED)
    if f.branch:
        qs = qs.filter(branch=f.branch)
    if f.employee:
        qs = qs.filter(owner=f.employee)
    return qs


def _lines(user: Any, f: Filters) -> Any:
    from sales.models import InvoiceLine

    qs = InvoiceLine.objects.filter(
        invoice__in=_invoices(user, f),
        invoice__issue_date__gte=f.start,
        invoice__issue_date__lte=f.end,
    ).annotate(
        net=ExpressionWrapper(F("quantity") * F("unit_price") - F("discount"), output_field=DEC)
    )
    if f.service:
        qs = qs.filter(service_type=f.service)
    return qs


def _changes(user: Any, f: Filters) -> tuple[Any, Any]:
    """Reissues and approved refunds in the period on lines the user can see."""
    from sales.constants import RefundStatus
    from sales.models import LineRefund, LineReissue

    scope = {"line__invoice__in": _invoices(user, f)}
    if f.service:
        scope["line__service_type"] = f.service
    reissues = LineReissue.objects.filter(reissued_on__gte=f.start, reissued_on__lte=f.end, **scope)
    refunds = LineRefund.objects.filter(
        status=RefundStatus.APPROVED,
        approved_at__date__gte=f.start,
        approved_at__date__lte=f.end,
        **scope,
    )
    return reissues, refunds


def sales_by_service(user: Any, f: Filters) -> Result:
    """Revenue, volume and margin per service line (RP: sales by service)."""
    can_cost = user.has_perm("sales.view_cost_price")
    lines = _lines(user, f)
    reissues, refunds = _changes(user, f)
    data: dict[str, dict[str, Any]] = defaultdict(lambda: {"n": 0, "sales": ZERO, "cost": ZERO})
    for r in (
        lines.order_by()
        .values("service_type")
        .annotate(n=Count("pk"), sales=Sum("net"), cost=Sum("vendor_cost"))
    ):
        d = data[r["service_type"]]
        d["n"] += r["n"]
        d["sales"] += r["sales"] or ZERO
        d["cost"] += r["cost"] or ZERO
    for r in (
        reissues.order_by()
        .values("line__service_type")
        .annotate(s=Sum("customer_charge"), c=Sum("vendor_cost"))
    ):
        d = data[r["line__service_type"]]
        d["sales"] += r["s"] or ZERO
        d["cost"] += r["c"] or ZERO
    for r in (
        refunds.order_by()
        .values("line__service_type")
        .annotate(s=Sum("revenue_reversed"), c=Sum("vendor_refund_amount"))
    ):
        d = data[r["line__service_type"]]
        d["sales"] -= r["s"] or ZERO
        d["cost"] -= r["c"] or ZERO
    columns = [Column("Service line"), Column("Bookings", "num"), Column("Sales", "money")]
    if can_cost:
        columns += [
            Column("Vendor cost", "money"),
            Column("Gross profit", "money"),
            Column("Margin", "pct"),
        ]
    rows = []
    for service, d in sorted(data.items(), key=lambda kv: kv[1]["sales"], reverse=True):
        cells: list[Any] = [SERVICE_LABELS.get(service, service), d["n"], to_money(d["sales"])]
        if can_cost:
            profit = to_money(d["sales"] - d["cost"])
            cells += [to_money(d["cost"]), profit, pct(profit, d["sales"])]
        url = "/invoices/?" + _qs(
            service=service, date_from=f.start, date_to=f.end, branch=getattr(f.branch, "pk", "")
        )
        rows.append(Row(cells, url))
    total: list[Any] = ["Total", _sum(rows, 1), _sum(rows, 2)]
    tiles = [("Sales", total[2], "money")]
    if can_cost:
        total += [_sum(rows, 3), _sum(rows, 4), pct(_sum(rows, 4), _sum(rows, 2))]
        tiles.append(("Gross profit", total[4], "money"))
    tiles.append(("Bookings", total[1], "num"))
    result = Result(columns, rows, total, tiles, "Sales", 2)
    missing = lines.filter(vendor__isnull=False, vendor_cost__isnull=True).count()
    if can_cost and missing:
        result.notes.append(
            f"{missing} vendor line(s) have no cost yet, so their profit is overstated."
        )
    return result


def sales_by_person(user: Any, f: Filters) -> Result:
    """Employee performance: leads, conversions, sales and target achievement."""
    from crm.constants import LeadStage
    from users.models import User

    scope = _lead_scope(user, f)
    leads = scope.filter(created_at__date__gte=f.start, created_at__date__lte=f.end)
    won = scope.filter(
        stage=LeadStage.WON, closed_at__date__gte=f.start, closed_at__date__lte=f.end
    )
    lead_n = dict(leads.order_by().values_list("owner").annotate(n=Count("pk")))
    won_n = dict(won.order_by().values_list("owner").annotate(n=Count("pk")))
    sales = dict(_lines(user, f).order_by().values_list("invoice__owner").annotate(s=Sum("net")))
    targets: dict[Any, Decimal] = {}
    try:
        from hr.models import SalesTarget

        for owner_id, amount in (
            SalesTarget.objects.filter(
                employee__user__isnull=False, month__gte=f.start.replace(day=1), month__lte=f.end
            )
            .values_list("employee__user")
            .annotate(t=Sum("amount"))
        ):
            targets[owner_id] = amount
    except ImportError:  # pragma: no cover - hr not installed
        pass
    owner_ids = {k for k in (*lead_n, *won_n, *sales) if k}
    names = dict(User.objects.filter(pk__in=owner_ids).values_list("pk", "full_name"))
    rows = []
    for owner_id in owner_ids:
        s = to_money(sales.get(owner_id) or ZERO)
        target = targets.get(owner_id) if not f.service else None
        rows.append(
            Row(
                [
                    names.get(owner_id, "—"),
                    lead_n.get(owner_id, 0),
                    won_n.get(owner_id, 0),
                    pct(won_n.get(owner_id, 0), lead_n.get(owner_id, 0)),
                    s,
                    target,
                    pct(s, target) if target else None,
                ],
                "/invoices/?" + _qs(owner=owner_id, date_from=f.start, date_to=f.end),
            )
        )
    rows.sort(key=lambda r: r.cells[4], reverse=True)
    columns = [
        Column("Salesperson"),
        Column("Leads", "num"),
        Column("Won", "num"),
        Column("Conversion", "pct"),
        Column("Sales", "money"),
        Column("Target", "money"),
        Column("Achieved", "pct"),
    ]
    t_leads, t_won, t_sales = _sum(rows, 1), _sum(rows, 2), _sum(rows, 4)
    t_target = sum((r.cells[5] for r in rows if r.cells[5]), ZERO)
    total = [
        "Total",
        t_leads,
        t_won,
        pct(t_won, t_leads),
        t_sales,
        t_target or None,
        pct(t_sales, t_target),
    ]
    tiles = [
        ("Team sales", t_sales, "money"),
        ("Leads won", t_won, "num"),
        ("Conversion", pct(t_won, t_leads), "pct"),
    ]
    result = Result(columns, rows, total, tiles, "Sales", 4)
    if f.service:
        result.notes.append(
            "Targets are for all services, so they are hidden while a service is selected."
        )
    return result


AGE_BUCKETS = [
    ("Not yet due", None, 0),
    ("1–15 days late", 1, 15),
    ("16–30 days late", 16, 30),
    ("31–60 days late", 31, 60),
    ("Over 60 days", 61, None),
]


def receivables_ageing(user: Any, f: Filters) -> Result:
    """Who owes us and for how long, as of the end date."""
    as_of = f.end
    invoices = (
        _invoices(user, f).filter(issue_date__lte=as_of).with_totals().filter(balance_due__gt=0)
    )
    if f.service:
        invoices = invoices.filter(lines__service_type=f.service).distinct()
    counts = {label: 0 for label, _lo, _hi in AGE_BUCKETS}
    amounts = {label: ZERO for label, _lo, _hi in AGE_BUCKETS}
    for inv in invoices.only("pk", "due_date"):
        late = (as_of - inv.due_date).days
        for label, lo, hi in AGE_BUCKETS:
            if (lo is None and late <= hi) or (
                lo is not None and late >= lo and (hi is None or late <= hi)
            ):
                counts[label] += 1
                amounts[label] += inv.balance_due
                break
    rows = [
        Row(
            [label, counts[label], to_money(amounts[label])],
            "/invoices/?" + ("status=UNPAID" if lo is None else "overdue=1"),
        )
        for label, lo, _hi in AGE_BUCKETS
    ]
    total = ["Total", _sum(rows, 1), _sum(rows, 2)]
    late_amount = total[2] - rows[0].cells[2]
    tiles = [
        ("Total due", total[2], "money"),
        ("Late", late_amount, "money"),
        ("Invoices open", total[1], "num"),
    ]
    return Result(
        [Column("Age"), Column("Invoices", "num"), Column("Amount due", "money")],
        rows,
        total,
        tiles,
        "Amount due",
        2,
    )


def vendor_payables(user: Any, f: Filters) -> Result:
    """What we owe suppliers, by vendor (open vendor costs after payments)."""
    from vendors.services import dues

    grouped: dict[Any, dict[str, Any]] = {}
    week = timezone.localdate() + dt.timedelta(days=7)
    due_week = ZERO
    for d in dues():
        line = d.line
        if f.branch and line.invoice.branch_id != f.branch.pk:
            continue
        if f.service and line.service_type != f.service:
            continue
        g = grouped.setdefault(
            d.vendor.pk, {"vendor": d.vendor, "n": 0, "owe": ZERO, "next": d.due_date}
        )
        g["n"] += 1
        g["owe"] += d.remaining
        g["next"] = min(g["next"], d.due_date)
        if d.due_date <= week:
            due_week += d.remaining
    rows = [
        Row(
            [g["vendor"].name, g["n"], to_money(g["owe"]), g["next"]], f"/vendors/{g['vendor'].pk}/"
        )
        for g in sorted(grouped.values(), key=lambda g: g["owe"], reverse=True)
    ]
    total = ["Total", _sum(rows, 1), _sum(rows, 2), None]
    tiles = [
        ("Total we owe", total[2], "money"),
        ("Due within 7 days", to_money(due_week), "money"),
        ("Vendors", len(rows), "num"),
    ]
    result = Result(
        [
            Column("Vendor"),
            Column("Open bills", "num"),
            Column("We owe", "money"),
            Column("Next due", "date"),
        ],
        rows,
        total,
        tiles,
        "We owe",
        2,
    )
    result.ignored = ["employee"]
    return result


def _lead_scope(user: Any, f: Filters) -> Any:
    from crm.models import Lead

    qs = Lead.objects.visible_to(user)
    if f.branch:
        qs = qs.filter(branch=f.branch)
    if f.service:
        qs = qs.filter(service=f.service)
    if f.employee:
        qs = qs.filter(owner=f.employee)
    return qs


def lead_channels(user: Any, f: Filters) -> Result:
    """Where good leads come from: leads, wins and conversion per source."""
    from crm.constants import LeadStage

    leads = _lead_scope(user, f).filter(created_at__date__gte=f.start, created_at__date__lte=f.end)
    rows = []
    for r in (
        leads.order_by()
        .values("source", "source__name")
        .annotate(
            n=Count("pk"),
            won=Count("pk", filter=Q(stage=LeadStage.WON)),
            lost=Count("pk", filter=Q(stage=LeadStage.LOST)),
        )
        .order_by("-n")
    ):
        rows.append(
            Row(
                [
                    r["source__name"],
                    r["n"],
                    r["won"],
                    r["lost"],
                    pct(r["won"], r["n"]),
                ],
                "/leads/?" + _qs(source=r["source"]),
            )
        )
    t = ["Total", _sum(rows, 1), _sum(rows, 2), _sum(rows, 3), None]
    t[4] = pct(t[2], t[1])
    tiles = [("Leads", t[1], "num"), ("Won", t[2], "num"), ("Conversion", t[4], "pct")]
    return Result(
        [
            Column("Channel"),
            Column("Leads", "num"),
            Column("Won", "num"),
            Column("Lost", "num"),
            Column("Conversion", "pct"),
        ],
        rows,
        t,
        tiles,
        "Leads",
        1,
    )


def lead_loss(user: Any, f: Filters) -> Result:
    """Lost leads by reason, with the source and salesperson they come from most."""
    from crm.constants import LeadStage

    lost = (
        _lead_scope(user, f)
        .filter(stage=LeadStage.LOST, closed_at__date__gte=f.start, closed_at__date__lte=f.end)
        .select_related("loss_reason", "owner", "source")
    )
    by_reason: dict[str, list[Any]] = defaultdict(list)
    for lead in lost:
        by_reason[str(lead.loss_reason or "No reason")].append(lead)
    total_lost = sum(len(v) for v in by_reason.values())
    rows = []
    for reason, items in sorted(by_reason.items(), key=lambda kv: len(kv[1]), reverse=True):
        top_source = Counter(i.source.name for i in items).most_common(1)[0][0]
        top_person = Counter(str(i.owner or "Unassigned") for i in items).most_common(1)[0][0]
        rows.append(
            Row(
                [reason, len(items), pct(len(items), total_lost), top_source, top_person],
                "/leads/?stage=LOST",
            )
        )
    tiles = [("Lost leads", total_lost, "num"), ("Reasons", len(rows), "num")]
    if rows:
        tiles.append(("Top reason", rows[0].cells[0], "text"))
    return Result(
        [
            Column("Reason"),
            Column("Lost", "num"),
            Column("Share", "pct"),
            Column("Top source"),
            Column("Top salesperson"),
        ],
        rows,
        ["Total", total_lost, pct(total_lost, total_lost) if total_lost else None, None, None],
        tiles,
        "Lost leads",
        1,
    )


def visa_results(user: Any, f: Filters) -> Result:
    """Approval rate and turnaround per country."""
    from operations.models import ServiceCase

    cases = ServiceCase.objects.visible_to(user).filter(
        service_type=ServiceType.VISA, created_at__date__gte=f.start, created_at__date__lte=f.end
    )
    if f.branch:
        cases = cases.filter(branch=f.branch)
    if f.employee:
        cases = cases.filter(Q(owner=f.employee) | Q(assigned_to=f.employee))
    data: dict[str, dict[str, Any]] = defaultdict(lambda: {"n": 0, "ok": 0, "no": 0, "days": []})
    for case in cases.only("country", "outcome", "created_at", "decided_at"):
        d = data[case.country or "Not set"]
        d["n"] += 1
        if case.outcome == "APPROVED":
            d["ok"] += 1
        elif case.outcome == "REJECTED":
            d["no"] += 1
        if case.decided_at:
            d["days"].append((case.decided_at - case.created_at).days)
    rows = []
    for country, d in sorted(data.items(), key=lambda kv: kv[1]["n"], reverse=True):
        avg = round(sum(d["days"]) / len(d["days"])) if d["days"] else None
        rows.append(
            Row(
                [country, d["n"], d["ok"], d["no"], pct(d["ok"], d["ok"] + d["no"]), avg],
                "/cases/?" + _qs(q=country, status=""),
            )
        )
    n, ok, no = _sum(rows, 1), _sum(rows, 2), _sum(rows, 3)
    days = [x for d in data.values() for x in d["days"]]
    total = ["Total", n, ok, no, pct(ok, ok + no), round(sum(days) / len(days)) if days else None]
    fastest = min(
        (r for r in rows if r.cells[5] is not None), key=lambda r: r.cells[5], default=None
    )
    tiles = [("Applications", n, "num"), ("Approval rate", total[4], "pct")]
    tiles.append(
        ("Fastest", f"{fastest.cells[0]} · {fastest.cells[5]} days" if fastest else "—", "text")
    )
    result = Result(
        [
            Column("Country"),
            Column("Applications", "num"),
            Column("Approved", "num"),
            Column("Refused", "num"),
            Column("Approval rate", "pct"),
            Column("Avg days", "num"),
        ],
        rows,
        total,
        tiles,
        "Applications",
        1,
    )
    result.ignored = ["service"]
    return result


def customers(user: Any, f: Filters) -> Result:
    """Top-value customers in the period, with new, repeat and inactive counts."""
    from customers.models import Customer

    lines = _lines(user, f)
    per_customer = (
        lines.order_by()
        .values("invoice__customer")
        .annotate(bookings=Count("invoice", distinct=True), sales=Sum("net"))
        .order_by("-sales")
    )
    ids = [r["invoice__customer"] for r in per_customer]
    invoices = _invoices(user, Filters(f.start, f.end, f.branch, "", f.employee))
    firsts = dict(
        invoices.filter(customer_id__in=ids).values_list("customer").annotate(d=Min("issue_date"))
    )
    lasts = dict(
        invoices.filter(customer_id__in=ids).values_list("customer").annotate(d=Max("issue_date"))
    )
    names = dict(Customer.objects.filter(pk__in=ids).values_list("pk", "name"))
    rows = []
    repeat = 0
    for r in per_customer[:50]:
        cid = r["invoice__customer"]
        is_repeat = firsts.get(cid) and firsts[cid] < f.start
        repeat += int(bool(is_repeat))
        rows.append(
            Row(
                [
                    names.get(cid, "—"),
                    r["bookings"],
                    to_money(r["sales"] or ZERO),
                    lasts.get(cid),
                    "Repeat" if is_repeat else "New",
                ],
                f"/customers/{cid}/",
            )
        )
    scoped = Customer.objects.visible_to(user)
    if f.branch:
        scoped = scoped.filter(branch=f.branch)
    new = scoped.filter(created_at__date__gte=f.start, created_at__date__lte=f.end).count()
    cutoff = f.end - dt.timedelta(days=365)
    recent = invoices.filter(issue_date__gt=cutoff).values("customer")
    inactive = scoped.filter(invoices__state="CONFIRMED").exclude(pk__in=recent).distinct().count()
    tiles = [
        ("New customers", new, "num"),
        ("Repeat customers", repeat, "num"),
        ("Inactive 12+ months", inactive, "num"),
    ]
    result = Result(
        [
            Column("Customer"),
            Column("Bookings", "num"),
            Column("Sales", "money"),
            Column("Last booking", "date"),
            Column("Type"),
        ],
        rows,
        ["Top 50", _sum(rows, 1), _sum(rows, 2), None, None],
        tiles,
        "Sales",
        2,
    )
    if len(ids) > 50:
        result.notes.append(f"Showing the top 50 of {len(ids)} customers.")
    return result


def money_flow(user: Any, f: Filters) -> Result:
    """Money in and out per day (per month for ranges over two months)."""
    from finance.models import Expense
    from sales.models import CustomerRefundPayout, Payment
    from vendors.models import VendorPayment

    monthly = (f.end - f.start).days > 62

    def key(day: dt.date) -> dt.date:
        return day.replace(day=1) if monthly else day

    sources = {
        1: Payment.objects.visible_to(user).filter(received_on__range=(f.start, f.end)),
        2: VendorPayment.objects.filter(paid_on__range=(f.start, f.end)),
        3: CustomerRefundPayout.objects.filter(paid_on__range=(f.start, f.end)),
        4: Expense.objects.visible_to(user).filter(spent_on__range=(f.start, f.end)),
    }
    date_field = {1: "received_on", 2: "paid_on", 3: "paid_on", 4: "spent_on"}
    if f.branch:
        sources[1] = sources[1].filter(branch=f.branch)
        sources[2] = sources[2].filter(branch=f.branch)
        sources[3] = sources[3].filter(refund__line__invoice__branch=f.branch)
        sources[4] = sources[4].filter(branch=f.branch)
    table: dict[dt.date, list[Decimal]] = defaultdict(lambda: [ZERO, ZERO, ZERO, ZERO])
    for col, qs in sources.items():
        for day, amount in qs.order_by().values_list(date_field[col]).annotate(t=Sum("amount")):
            table[key(day)][col - 1] += amount or ZERO
    rows = []
    for day in sorted(table):
        received, vendors, payouts, expenses = table[day]
        label = day.strftime("%B %Y") if monthly else day
        rows.append(
            Row(
                [
                    label,
                    received,
                    vendors,
                    payouts,
                    expenses,
                    received - vendors - payouts - expenses,
                ]
            )
        )
    sums = [_sum(rows, i) if rows else ZERO for i in range(1, 6)]
    total = ["Total", *sums]
    out = sums[1] + sums[2] + sums[3]
    tiles = [
        ("Money in", total[1], "money"),
        ("Money out", out, "money"),
        ("Net", total[5], "money"),
    ]
    result = Result(
        [
            Column("Month" if monthly else "Date", "text" if monthly else "date"),
            Column("Received", "money"),
            Column("Vendor payments", "money"),
            Column("Refund payouts", "money"),
            Column("Expenses", "money"),
            Column("Net", "money"),
        ],
        rows,
        total,
        tiles,
        "Received",
        1,
    )
    result.ignored = ["service", "employee"]
    return result


def refunds(user: Any, f: Filters) -> Result:
    """Refund requests in the period by service, with outcomes and amounts."""
    from sales.constants import RefundStatus
    from sales.models import LineRefund

    qs = LineRefund.objects.filter(
        line__invoice__in=_invoices(user, f),
        created_at__date__gte=f.start,
        created_at__date__lte=f.end,
    )
    if f.service:
        qs = qs.filter(line__service_type=f.service)
    approved = Q(status=RefundStatus.APPROVED)
    rows = []
    for r in (
        qs.order_by()
        .values("line__service_type")
        .annotate(
            n=Count("pk"),
            ok=Count("pk", filter=approved),
            no=Count("pk", filter=Q(status=RefundStatus.REJECTED)),
            waiting=Count("pk", filter=Q(status=RefundStatus.REQUESTED)),
            to_customer=Sum("customer_refund_amount", filter=approved),
            charges=Sum("refund_charge", filter=approved),
        )
        .order_by("-n")
    ):
        rows.append(
            Row(
                [
                    SERVICE_LABELS.get(r["line__service_type"], r["line__service_type"]),
                    r["n"],
                    r["ok"],
                    r["no"],
                    r["waiting"],
                    to_money(r["to_customer"] or ZERO),
                    to_money(r["charges"] or ZERO),
                ],
                "/refunds/",
            )
        )
    total = ["Total", *(_sum(rows, i) for i in range(1, 7))]
    tiles = [
        ("Refund requests", total[1], "num"),
        ("Refunded to customers", total[5], "money"),
        ("Our refund charges", total[6], "money"),
    ]
    return Result(
        [
            Column("Service"),
            Column("Requests", "num"),
            Column("Approved", "num"),
            Column("Rejected", "num"),
            Column("Waiting", "num"),
            Column("Refund to customers", "money"),
            Column("Our charges", "money"),
        ],
        rows,
        total,
        tiles,
        "Requests",
        1,
    )


def loans(user: Any, f: Filters) -> Result:
    """Loans outstanding, collected and paid (FR-069)."""
    from investments.models import Loan, LoanInstalment

    qs = Loan.objects.filter(start_date__lte=f.end)
    if f.branch:
        qs = qs.filter(branch=f.branch)
    rows = []
    paid_out = collected = ZERO
    for loan in qs.order_by("direction", "start_date"):
        period = LoanInstalment.objects.filter(loan=loan, paid_on__range=(f.start, f.end))
        moved = period.aggregate(p=Sum("principal_part"), i=Sum("interest_part"))
        repaid = (
            LoanInstalment.objects.filter(loan=loan, paid_on__lte=f.end).aggregate(
                t=Sum("principal_part")
            )["t"]
            or ZERO
        )
        amount = (moved["p"] or ZERO) + (moved["i"] or ZERO)
        if loan.direction == "TAKEN":
            paid_out += amount
        else:
            collected += amount
        rows.append(
            Row(
                [
                    loan.number,
                    loan.get_direction_display(),
                    loan.counterparty,
                    loan.principal,
                    amount,
                    moved["i"] or ZERO,
                    loan.principal - repaid,
                ],
                f"/loans/{loan.pk}/",
            )
        )
    owed = sum((r.cells[6] for r in rows if r.cells[1] == "Loan taken"), ZERO)
    tiles = [
        ("We owe", owed, "money"),
        ("Paid this period", paid_out, "money"),
        ("Collected this period", collected, "money"),
    ]
    result = Result(
        [
            Column("Loan"),
            Column("Type"),
            Column("Lender / borrower"),
            Column("Amount", "money"),
            Column("Instalments in period", "money"),
            Column("Interest in period", "money"),
            Column("Outstanding", "money"),
        ],
        rows,
        ["Total", None, None, _sum(rows, 3), _sum(rows, 4), _sum(rows, 5), _sum(rows, 6)],
        tiles,
        "Outstanding",
        6,
    )
    result.ignored = ["service", "employee"]
    return result


REPORTS: list[ReportDef] = [
    ReportDef(
        "sales-by-service",
        "Sales by service line",
        "Sales, bookings and profit",
        ("sales.view_invoice",),
        True,
        sales_by_service,
        pages=("sales:invoice-list",),
    ),
    ReportDef(
        "employee-performance",
        "Sales by salesperson",
        "Leads, wins, sales and targets",
        ("sales.view_invoice", "crm.view_lead"),
        True,
        sales_by_person,
        pages=("sales:invoice-list", "crm:lead-list"),
    ),
    ReportDef(
        "receivables",
        "Receivables ageing",
        "Who owes us, and for how long",
        ("sales.view_invoice",),
        False,
        receivables_ageing,
        pages=("sales:invoice-list",),
    ),
    ReportDef(
        "vendor-payables",
        "Vendor dues",
        "What we owe suppliers",
        ("vendors.view_vendor", "sales.view_cost_price"),
        False,
        vendor_payables,
        ("branch", "service"),
        pages=("vendors:dues",),
    ),
    ReportDef(
        "lead-channels",
        "Lead conversion by channel",
        "Where good leads come from",
        ("crm.view_lead",),
        True,
        lead_channels,
        pages=("crm:lead-list",),
    ),
    ReportDef(
        "lead-loss",
        "Lead loss",
        "Why leads are lost, by reason",
        ("crm.view_lead",),
        True,
        lead_loss,
        pages=("crm:lead-list",),
    ),
    ReportDef(
        "visa-results",
        "Visa results by country",
        "Approval rate and turnaround",
        ("operations.view_servicecase",),
        True,
        visa_results,
        ("branch", "employee"),
        pages=("operations:case-list",),
    ),
    ReportDef(
        "customers",
        "Customers",
        "Top value, new, repeat and inactive",
        ("sales.view_invoice", "customers.view_customer"),
        True,
        customers,
        pages=("sales:invoice-list", "customers:list"),
    ),
    ReportDef(
        "money-flow",
        "Money in & out",
        "Payments, vendor payments, payouts, expenses",
        ("finance.view_profit_loss",),
        True,
        money_flow,
        ("branch",),
        pages=("finance:profit-loss",),
    ),
    ReportDef(
        "refunds",
        "Refunds",
        "Requests, approvals and amounts",
        ("sales.view_linerefund",),
        True,
        refunds,
        pages=("sales:refund-list",),
    ),
    ReportDef(
        "loans",
        "Loans",
        "Outstanding, paid and collected",
        ("investments.view_loan",),
        True,
        loans,
        ("branch",),
        pages=("investments:loan-list",),
    ),
]
BY_KEY = {r.key: r for r in REPORTS}


def available(user: Any) -> list[ReportDef]:
    """Reports the user may open."""
    return [r for r in REPORTS if r.allowed(user)]


def any_report_perms() -> tuple[str, ...]:
    """Permissions that open at least one report (menu visibility)."""
    return tuple(sorted({p for r in REPORTS for p in r.perms[:1]}))
