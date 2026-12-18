"""CRM report (PRD RP-04, RP-07): how the pipeline and each salesperson are doing.

Read-only. Every figure is counted from the leads, stage changes and follow-ups the user may see
(`visible_to`), so a sales manager sees their team and the owner sees the company.

- "New" counts leads that arrived in the period.
- "Won" and "lost" count leads closed in the period, whenever they arrived; the win rate is
  won ÷ (won + lost).
- "First reply" is the median wait for a first reply on WhatsApp and Messenger leads; leads
  entered by staff start from a conversation, so they have no reply time to measure.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from functools import cached_property
from decimal import ROUND_HALF_UP, Decimal
from statistics import median
from typing import Any
from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _

from company.services import get_settings
from core.constants import Module
from core.dates import comparison_range, month_bounds
from core.money import ZERO, to_money
from crm.constants import (
    AUTO_SOURCES,
    OPEN_STAGES,
    ChangeReason,
    FollowUpStatus,
    LeadScore,
    LeadService,
    LeadStage,
)
from crm.models import FollowUp, Lead, LeadSource, LeadStageChange

# An open lead with no stage or owner change for this many days is "not moving".
STALE_DAYS = 14
# Staff who work leads; idle ones are listed too, so the owner sees who has nothing.
SELLER_PERM = "crm.change_lead"


def rate(part: int, whole: int) -> Decimal | None:
    """`part` as a percentage of `whole`, one decimal; None without a base."""
    if not whole:
        return None
    return (Decimal(part) * 100 / Decimal(whole)).quantize(Decimal("0.1"), ROUND_HALF_UP)


def change(current: int, previous: int) -> Decimal | None:
    """Percentage change from `previous`; None when there is nothing to compare with."""
    if not previous:
        return None
    return (Decimal(current - previous) * 100 / Decimal(previous)).quantize(
        Decimal("0.1"), ROUND_HALF_UP
    )


def format_minutes(minutes: float | None) -> str:
    """`45 min`, `2 h 5 min`, `1 d 3 h`: short enough for a table cell."""
    if minutes is None:
        return "—"
    total = int(round(minutes))
    days, rest = divmod(total, 60 * 24)
    hours, mins = divmod(rest, 60)
    if days:
        return f"{days} d {hours} h" if hours else f"{days} d"
    if hours:
        return f"{hours} h {mins} min" if mins else f"{hours} h"
    return f"{mins} min"


@dataclass(frozen=True)
class ReportFilters:
    """What the user picked: a date range plus optional service and channel."""

    start: dt.date
    end: dt.date
    service: str = ""
    source: str = ""

    def list_query(self, **extra: Any) -> str:
        """Lead list URL narrowed to these filters plus `extra`."""
        return self._url("crm:lead-list", extra)

    def arrived(self, **extra: Any) -> str:
        """Lead list: leads that arrived in the period."""
        return self.list_query(arrived_from=self.start, arrived_to=self.end, **extra)

    def closed(self, stage: str, **extra: Any) -> str:
        """Lead list: leads won (or lost) in the period, whenever they arrived."""
        return self.list_query(stage=stage, closed_from=self.start, closed_to=self.end, **extra)

    def follow_ups(self, **extra: Any) -> str:
        """Follow-ups page: lead follow-ups narrowed to these filters plus `extra`."""
        return self._url("crm:followup-list", {"about": "lead", **extra})

    def _url(self, name: str, extra: dict[str, Any]) -> str:
        params = {
            "service": self.service,
            "source": self.source,
            **extra,
        }
        # An empty `status` is kept: on the follow-ups page it means "all", not "to do".
        query = urlencode({k: v for k, v in params.items() if v not in (None, "") or k == "status"})
        return reverse(name) + (f"?{query}" if query else "")


def filters_from_query(params: Any, today: dt.date) -> ReportFilters:
    """Filters from the query string. Unknown values are ignored; reversed dates are swapped."""
    start, end = month_bounds(today)
    start, end = _date(params.get("start")) or start, _date(params.get("end")) or end
    if end < start:
        start, end = end, start
    service = params.get("service") or ""
    source = params.get("source") or ""
    return ReportFilters(
        start,
        end,
        service if service in LeadService.values else "",
        source if source and LeadSource.objects.filter(code=source).exists() else "",
    )


def _date(value: str | None) -> dt.date | None:
    try:
        return parse_date(value or "")
    except ValueError:
        return None


def filter_choices() -> dict[str, Any]:
    """Options for the service and channel selects."""
    return {
        "services": LeadService.choices,
        "sources": LeadSource.objects.values_list("code", "name"),
    }


# --------------------------------------------------------------------------- rows


@dataclass
class StaffRow:
    """One salesperson's figures; `user` is None for leads nobody owns yet."""

    user: Any
    filters: ReportFilters
    new: int = 0
    added: int = 0
    assigned: int = 0
    open: int = 0
    no_next_step: int = 0
    won: int = 0
    lost: int = 0
    follow_ups_due: int = 0
    follow_ups_done: int = 0
    overdue: int = 0
    reply_median: float | None = None
    won_value: Decimal | None = None

    @property
    def win_rate(self) -> Decimal | None:
        """Won ÷ closed in the period."""
        return rate(self.won, self.won + self.lost)

    @property
    def reply_text(self) -> str:
        """Median first reply, as text."""
        return format_minutes(self.reply_median)

    @property
    def total(self) -> int:
        """Leads of the period that are theirs: assigned to them plus added by them."""
        return self.assigned + self.added

    @cached_property
    def urls(self) -> dict[str, str]:
        """Where each figure leads: the lead list or follow-ups behind it.

        Leads nobody owns have no one who added or followed them up, so those links are empty.
        """
        f, pk = self.filters, self.user.pk if self.user else None
        owner = pk or "none"
        urls = {
            "new": f.arrived(owner=owner),
            "open": f.list_query(owner=owner, open=1),
            "no_next_step": f.list_query(owner=owner, no_next=1),
            "won": f.closed(LeadStage.WON, owner=owner),
            "lost": f.closed(LeadStage.LOST, owner=owner),
            "total": f.arrived(owner="none"),
            "assigned": f.arrived(owner="none"),
            "added": "",
            "follow_ups_due": "",
            "follow_ups_done": "",
            "overdue": "",
        }
        if pk:
            urls["total"] = f.arrived(staff=pk)
            urls["assigned"] = f.arrived(assigned_to=pk)
            urls["added"] = f.arrived(added_by=pk)
            urls["follow_ups_due"] = f.follow_ups(
                status="", assigned=pk, due_from=f.start, due_to=f.end
            )
            urls["follow_ups_done"] = f.follow_ups(
                status=FollowUpStatus.DONE, assigned=pk, done_from=f.start, done_to=f.end
            )
            urls["overdue"] = f.follow_ups(status=FollowUpStatus.PENDING, overdue=1, assigned=pk)
        return urls

    @property
    def is_idle(self) -> bool:
        """Nothing owned, closed or followed up in the period."""
        return not (
            self.total
            or self.new
            or self.open
            or self.won
            or self.lost
            or self.follow_ups_due
            or self.follow_ups_done
        )


@dataclass
class Breakdown:
    """Leads per channel or service."""

    key: str
    label: str
    filters: ReportFilters
    param: str
    new: int = 0
    won: int = 0
    lost: int = 0

    @property
    def win_rate(self) -> Decimal | None:
        """Won ÷ closed in the period."""
        return rate(self.won, self.won + self.lost)

    @property
    def is_quiet(self) -> bool:
        """No lead arrived or closed in the period."""
        return not (self.new or self.won or self.lost)

    @cached_property
    def urls(self) -> dict[str, str]:
        """The leads behind the new, won and lost figures."""
        f, narrow = self.filters, {self.param: self.key}
        return {
            "new": f.arrived(**narrow),
            "won": f.closed(LeadStage.WON, **narrow),
            "lost": f.closed(LeadStage.LOST, **narrow),
        }


@dataclass
class StageRow:
    """Open leads in one pipeline stage now."""

    stage: str
    label: str
    url: str
    count: int = 0
    budget: Decimal = ZERO
    stale: int = 0


@dataclass
class ReasonRow:
    """Leads lost for one reason in the period."""

    reason: str
    count: int
    share: Decimal | None


@dataclass(frozen=True)
class ChartPart:
    """One segment of a chart bar; `x` and `width` are SVG units out of 100, as text."""

    key: str
    value: int
    x: str
    width: str


@dataclass(frozen=True)
class ChartRow:
    """One salesperson's bar: its segments, their sum and (for outcomes) the win rate."""

    label: str
    parts: list[ChartPart]
    total: int
    rate: Decimal | None = None


def _svg_unit(value: int, scale: int) -> Decimal:
    """`value` as a share of `scale`, out of 100, two decimals."""
    return (Decimal(value) * 100 / Decimal(scale)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def bar_chart(
    rows: list[tuple[str, Any]], keys: tuple[str, ...], funnel: bool = False
) -> list[ChartRow]:
    """Stacked bars of the `keys` figures of each (label, row), biggest first.

    Every bar uses the same scale (the biggest sum), so lengths compare rows. Rows with nothing
    are left out, unless `funnel` keeps every row in its own order (pipeline stages). Widths are
    formatted here, so the template writes them as they are whatever the active locale. Rows
    with `won` and `lost` carry their win rate.
    """
    sums = [(label, r, [getattr(r, k) for k in keys]) for label, r in rows]
    if not funnel:
        sums = sorted(
            (item for item in sums if sum(item[2])), key=lambda item: (-sum(item[2]), item[0])
        )
    if not any(sum(values) for _, _, values in sums):
        return []
    scale = max(sum(values) for _, _, values in sums)
    chart = []
    for label, r, values in sums:
        parts, x = [], Decimal(0)
        for key, value in zip(keys, values):
            width = _svg_unit(value, scale)
            parts.append(ChartPart(key, value, f"{x:.2f}", f"{width:.2f}"))
            x += width
        won, lost = getattr(r, "won", 0), getattr(r, "lost", 0)
        chart.append(ChartRow(label, parts, sum(values), rate(won, won + lost)))
    return chart


def chart_data(chart: list[ChartRow], series: dict[str, str]) -> dict[str, Any]:
    """`chart` as plain data for the chart script (`json_script`): names, one series per part."""
    return {
        "labels": [r.label for r in chart],
        "series": [
            {
                "key": key,
                "label": label,
                "values": [p.value for r in chart for p in r.parts if p.key == key],
            }
            for key, label in series.items()
        ],
        "rates": [None if r.rate is None else str(r.rate) for r in chart],
        "rateLabel": _("Win rate"),
    }


# A pie with more slices than this folds the smallest into one "N more" slice: past six,
# slices get too thin to tell apart and the palette runs out.
PIE_SLICES = 6


def pie_data(items: list[tuple[str, int]]) -> dict[str, Any]:
    """(label, count) pairs as a pie for the chart script: biggest first, empty ones left out.

    Shares are worked out here with `rate()`, so the pie, its legend and the tables round alike.
    """
    items = sorted(((label, n) for label, n in items if n), key=lambda i: (-i[1], i[0]))
    rest = len(items) > PIE_SLICES
    if rest:
        tail = items[PIE_SLICES - 1 :]
        more = _("%(count)s more") % {"count": len(tail)}
        items = items[: PIE_SLICES - 1] + [(more, sum(n for _label, n in tail))]
    total = sum(n for _label, n in items)
    return {
        "kind": "pie",
        "labels": [label for label, _n in items],
        "values": [n for _label, n in items],
        "shares": [str(rate(n, total)) for _label, n in items],
        "total": total,
        "rest": rest,
    }


@dataclass
class CrmReport:
    """Everything the CRM report page shows."""

    filters: ReportFilters
    previous: tuple[dt.date, dt.date]
    new: int = 0
    won: int = 0
    lost: int = 0
    prev_new: int = 0
    prev_won: int = 0
    prev_lost: int = 0
    reply_median: float | None = None
    replied_in_target: Decimal | None = None
    target_minutes: int = 0
    pipeline_total: int = 0
    pipeline_budget: Decimal = ZERO
    unassigned: int = 0
    not_replied: int = 0
    overdue: int = 0
    no_next_step: int = 0
    show_value: bool = False
    staff: list[StaffRow] = field(default_factory=list)
    pipeline: list[StageRow] = field(default_factory=list)
    scores: dict[str, int] = field(default_factory=dict)
    channels: list[Breakdown] = field(default_factory=list)
    services: list[Breakdown] = field(default_factory=list)
    reasons: list[ReasonRow] = field(default_factory=list)

    @property
    def win_rate(self) -> Decimal | None:
        """Won ÷ closed in the period."""
        return rate(self.won, self.won + self.lost)

    @property
    def prev_win_rate(self) -> Decimal | None:
        """Win rate of the period before."""
        return rate(self.prev_won, self.prev_won + self.prev_lost)

    @property
    def new_change(self) -> Decimal | None:
        """New leads against the period before."""
        return change(self.new, self.prev_new)

    @property
    def won_change(self) -> Decimal | None:
        """Wins against the period before."""
        return change(self.won, self.prev_won)

    @property
    def reply_text(self) -> str:
        """Median first reply, as text."""
        return format_minutes(self.reply_median)

    @property
    def top(self) -> StaffRow | None:
        """The salesperson with the most wins (rows are sorted that way)."""
        first = self.staff[0] if self.staff else None
        return first if first is not None and first.user is not None and first.won else None

    @property
    def won_value(self) -> Decimal:
        """Invoiced from leads won in the period."""
        return to_money(sum((r.won_value or ZERO for r in self.staff), ZERO))

    @property
    def unscored(self) -> int:
        """Open leads nobody has scored yet."""
        return self.scores.get("", 0)

    @property
    def closed(self) -> int:
        """Won plus lost in the period."""
        return self.won + self.lost

    @property
    def _people(self) -> list[tuple[str, StaffRow]]:
        """Staff rows by name for the charts; leads nobody owns have no bar (it is about people)."""
        return [(str(r.user), r) for r in self.staff if r.user is not None]

    @cached_property
    def outcome_chart(self) -> list[ChartRow]:
        """Leads each salesperson won and lost in the period, most closed first."""
        return bar_chart(self._people, ("won", "lost"))

    @cached_property
    def workload_chart(self) -> list[ChartRow]:
        """Leads of the period assigned to and added by each salesperson, busiest first."""
        return bar_chart(self._people, ("assigned", "added"))

    @property
    def outcome_chart_data(self) -> dict[str, Any]:
        """The wins-and-losses chart for the chart script."""
        return chart_data(self.outcome_chart, {"won": _("Won"), "lost": _("Lost")})

    @property
    def workload_pie_data(self) -> dict[str, Any]:
        """Each salesperson's share of the period's leads, as a pie."""
        return pie_data([(label, r.total) for label, r in self._people])

    @property
    def pipeline_chart_data(self) -> dict[str, Any]:
        """Open leads per stage, in stage order, for the chart script."""
        rows = [(s.label, s) for s in self.pipeline]
        return chart_data(bar_chart(rows, ("count",), funnel=True), {"count": _("Open leads")})

    @property
    def channel_pie_data(self) -> dict[str, Any]:
        """Where the period's new leads came from, as a pie."""
        return pie_data([(r.label, r.new) for r in self.channels])

    @property
    def service_pie_data(self) -> dict[str, Any]:
        """Which services the period's new leads asked for, as a pie."""
        return pie_data([(r.label, r.new) for r in self.services])

    @property
    def reason_pie_data(self) -> dict[str, Any]:
        """Why the period's lost leads were lost, as a pie."""
        return pie_data([(r.reason or _("No reason given"), r.count) for r in self.reasons])

    @cached_property
    def urls(self) -> dict[str, str]:
        """Where each summary tile leads: the leads or follow-ups behind its figure."""
        f = self.filters
        return {
            "new": f.arrived(),
            "won": f.closed(LeadStage.WON),
            "open": f.list_query(open=1),
            "not_replied": f.list_query(stage=LeadStage.NEW, no_reply=1),
            "unassigned": f.list_query(owner="none", open=1),
            "no_next_step": f.list_query(no_next=1),
            "overdue": f.follow_ups(status=FollowUpStatus.PENDING, overdue=1),
        }


# --------------------------------------------------------------------------- build


def _in(prefix: str, start: dt.date, end: dt.date) -> Q:
    return Q(**{f"{prefix}__date__gte": start, f"{prefix}__date__lte": end})


def _leads(user: Any, f: ReportFilters) -> Any:
    qs = Lead.objects.visible_to(user)
    if f.service:
        qs = qs.filter(service=f.service)
    if f.source:
        qs = qs.filter(source=f.source)
    return qs


def build(user: Any, f: ReportFilters, now: dt.datetime | None = None) -> CrmReport:
    """Compute the whole CRM report (team and leads) for the leads `user` may see."""
    now = now or timezone.now()
    report = build_team(user, f, now)
    _lead_sections(report, _leads(user, f), now)
    return report


def build_team(user: Any, f: ReportFilters, now: dt.datetime | None = None) -> CrmReport:
    """Totals and one row per salesperson: what the employee report shows."""
    now = now or timezone.now()
    leads = _leads(user, f)
    report = CrmReport(f, comparison_range(f.start, f.end))
    _totals(report, leads)
    rows = _staff_rows(report, user, leads, now)
    _replies(report, leads, rows)
    if user.has_perm("sales.view_invoice"):
        from sales.services import lead_sales_by_owner

        report.show_value = True
        values = lead_sales_by_owner(leads.filter(_won_q(f.start, f.end)), user)
        for row in rows.values():
            row.won_value = values.get(row.user.pk if row.user else None, ZERO)
    report.staff = sorted(
        rows.values(),
        key=lambda r: (
            r.user is None,
            -r.won,
            -(r.won_value or ZERO),
            -r.new,
            str(r.user or ""),
        ),
    )
    return report


def build_leads(user: Any, f: ReportFilters, now: dt.datetime | None = None) -> CrmReport:
    """Totals, pipeline, channels, services and loss reasons: what the lead report shows."""
    leads = _leads(user, f)
    report = CrmReport(f, comparison_range(f.start, f.end))
    _totals(report, leads)
    _lead_sections(report, leads, now or timezone.now())
    return report


def _lead_sections(report: CrmReport, leads: Any, now: dt.datetime) -> None:
    f = report.filters
    _pipeline(report, leads, now)
    active_sources = LeadSource.objects.filter(is_active=True).values_list("code", "name")
    report.channels = _breakdown(leads, f, "source", "source__name", "source", every=active_sources)
    report.services = _breakdown(leads, f, "service", None, "service", every=LeadService.choices)
    _reasons(report, leads)


def _won_q(start: dt.date, end: dt.date) -> Q:
    return Q(stage=LeadStage.WON) & _in("closed_at", start, end)


def _lost_q(start: dt.date, end: dt.date) -> Q:
    return Q(stage=LeadStage.LOST) & _in("closed_at", start, end)


def _totals(report: CrmReport, leads: Any) -> None:
    f, (p_start, p_end) = report.filters, report.previous
    open_q = Q(stage__in=OPEN_STAGES)
    t = leads.aggregate(
        new=Count("pk", filter=_in("created_at", f.start, f.end)),
        won=Count("pk", filter=_won_q(f.start, f.end)),
        lost=Count("pk", filter=_lost_q(f.start, f.end)),
        prev_new=Count("pk", filter=_in("created_at", p_start, p_end)),
        prev_won=Count("pk", filter=_won_q(p_start, p_end)),
        prev_lost=Count("pk", filter=_lost_q(p_start, p_end)),
        unassigned=Count("pk", filter=open_q & Q(owner__isnull=True)),
        not_replied=Count("pk", filter=Q(stage=LeadStage.NEW, first_response_at__isnull=True)),
    )
    for name, value in t.items():
        setattr(report, name, value)


def _team(user: Any, f: ReportFilters) -> list[Any]:
    """Active salespeople inside the user's CRM scope."""
    from users.services import active_users_with_perm, visible_scope

    scope = visible_scope(user, Module.CRM)
    people = [p for p in active_users_with_perm(SELLER_PERM) if not p.is_superuser]
    if scope.everything:
        return people
    return [p for p in people if p.pk in scope.user_ids]


def _staff_rows(report: CrmReport, user: Any, leads: Any, now: dt.datetime) -> dict[Any, StaffRow]:
    f = report.filters
    per_owner = (
        leads.order_by()
        .values("owner")
        .annotate(
            new=Count("pk", filter=_in("created_at", f.start, f.end)),
            won=Count("pk", filter=_won_q(f.start, f.end)),
            lost=Count("pk", filter=_lost_q(f.start, f.end)),
            open=Count("pk", filter=Q(stage__in=OPEN_STAGES)),
        )
    )
    pending = FollowUp.objects.filter(lead=OuterRef("pk"), status=FollowUpStatus.PENDING)
    no_next = dict(
        leads.open()
        .filter(~Exists(pending))
        .order_by()
        .values_list("owner")
        .annotate(n=Count("pk"))
    )
    added = dict(
        LeadStageChange.objects.filter(
            _in("created_at", f.start, f.end),
            lead__in=leads,
            reason=ChangeReason.CREATED,
            changed_by__isnull=False,
        )
        .order_by()
        .values_list("changed_by")
        .annotate(n=Count("pk"))
    )
    follow_ups = (
        FollowUp.objects.visible_to(user)
        .filter(lead__in=leads)
        .order_by()
        .values("assigned_to")
        .annotate(
            due=Count("pk", filter=_in("due_at", f.start, f.end)),
            done=Count(
                "pk",
                filter=Q(status=FollowUpStatus.DONE) & _in("completed_at", f.start, f.end),
            ),
            overdue=Count("pk", filter=Q(status=FollowUpStatus.PENDING, due_at__lt=now)),
        )
    )
    ids = {p.pk for p in _team(user, f)}
    ids |= {r["owner"] for r in per_owner} | set(added) | {r["assigned_to"] for r in follow_ups}
    users = {u.pk: u for u in get_user_model().objects.filter(pk__in=ids - {None})}
    rows = {pk: StaffRow(u, f) for pk, u in users.items()}

    def row(pk: Any) -> StaffRow:
        if pk not in rows:  # leads nobody owns yet
            rows[pk] = StaffRow(None, f)
        return rows[pk]

    for r in per_owner:
        target = row(r["owner"])
        target.new, target.won, target.lost, target.open = r["new"], r["won"], r["lost"], r["open"]
    for pk, n in no_next.items():
        row(pk).no_next_step = n
        report.no_next_step += n
    for pk, n in added.items():
        row(pk).added = n
    # Assigned: leads of the period someone owns that they did not add themselves (a lead added
    # by one salesperson and owned by another counts as added for the first, assigned for the
    # second). Leads nobody owns are "assigned" to the unassigned row.
    creator = LeadStageChange.objects.filter(
        lead=OuterRef("pk"), reason=ChangeReason.CREATED, changed_by__isnull=False
    ).values("changed_by")[:1]
    for owner, made_by in (
        leads.filter(_in("created_at", f.start, f.end))
        .annotate(made_by=Subquery(creator))
        .values_list("owner", "made_by")
    ):
        if owner is None or made_by != owner:
            row(owner).assigned += 1
    for r in follow_ups:
        target = row(r["assigned_to"])
        target.follow_ups_due, target.follow_ups_done = r["due"], r["done"]
        target.overdue = r["overdue"]
        report.overdue += r["overdue"]
    return rows


def _replies(report: CrmReport, leads: Any, rows: dict[Any, StaffRow]) -> None:
    f = report.filters
    waits: dict[Any, list[float]] = {}
    for owner, created, replied in leads.filter(
        _in("created_at", f.start, f.end),
        source__in=AUTO_SOURCES,
        first_response_at__isnull=False,
    ).values_list("owner", "created_at", "first_response_at"):
        waits.setdefault(owner, []).append(max((replied - created).total_seconds(), 0) / 60)
    every = [m for minutes in waits.values() for m in minutes]
    report.target_minutes = get_settings().lead_response_minutes
    if every:
        report.reply_median = median(every)
        within = sum(1 for m in every if m <= report.target_minutes)
        report.replied_in_target = rate(within, len(every))
    for owner, minutes in waits.items():  # every owner here has a row from `_staff_rows`
        rows[owner].reply_median = median(minutes)


def _pipeline(report: CrmReport, leads: Any, now: dt.datetime) -> None:
    f = report.filters
    labels = dict(LeadStage.choices)
    stages = {s: StageRow(s, str(labels[s]), f.list_query(stage=s)) for s in OPEN_STAGES}
    last_change = (
        LeadStageChange.objects.filter(lead=OuterRef("pk"))
        .order_by("-created_at")
        .values("created_at")[:1]
    )
    cutoff = now - dt.timedelta(days=STALE_DAYS)
    scores = {s: 0 for s in LeadScore.values} | {"": 0}
    for stage, budget, moved, score in (
        leads.open()
        .annotate(moved=Coalesce(Subquery(last_change), "created_at"))
        .values_list("stage", "budget", "moved", "score")
    ):
        row = stages[stage]
        row.count += 1
        row.budget += budget or ZERO
        row.stale += moved < cutoff
        scores[score] += 1
    for row in stages.values():
        row.budget = to_money(row.budget)
    report.pipeline = list(stages.values())
    report.pipeline_total = sum(r.count for r in report.pipeline)
    report.pipeline_budget = to_money(sum((r.budget for r in report.pipeline), ZERO))
    report.scores = scores


def _breakdown(
    leads: Any,
    f: ReportFilters,
    field_name: str,
    label_field: str | None,
    param: str,
    every: Any = None,
) -> list[Breakdown]:
    """Rows with leads in the period, busiest first; `every` (key, label) adds the quiet ones."""
    values = [field_name] + ([label_field] if label_field else [])
    labels = dict(LeadService.choices)
    rows = []
    for r in (
        leads.order_by()
        .values(*values)
        .annotate(
            new=Count("pk", filter=_in("created_at", f.start, f.end)),
            won=Count("pk", filter=_won_q(f.start, f.end)),
            lost=Count("pk", filter=_lost_q(f.start, f.end)),
        )
        .filter(Q(new__gt=0) | Q(won__gt=0) | Q(lost__gt=0))
    ):
        key = r[field_name]
        label = r[label_field] if label_field else str(labels.get(key, key))
        rows.append(Breakdown(key, label, f, param, r["new"], r["won"], r["lost"]))
    seen = {row.key for row in rows}
    rows += [Breakdown(k, str(lbl), f, param) for k, lbl in every or () if k not in seen]
    rows.sort(key=lambda b: (-b.new, -b.won, b.label))
    return rows


def _reasons(report: CrmReport, leads: Any) -> None:
    f = report.filters
    counts = (
        leads.filter(_lost_q(f.start, f.end))
        .order_by()
        .values("loss_reason__name")
        .annotate(n=Count("pk"))
        .order_by("-n", "loss_reason__name")
    )
    report.reasons = [
        ReasonRow(r["loss_reason__name"], r["n"], rate(r["n"], report.lost)) for r in counts
    ]
