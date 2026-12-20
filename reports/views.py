"""Reports page (prototype RP-01): report list, period switch, filters, tiles, bar chart, table, exports."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views import View

from audit.constants import AuditAction
from audit.services import record
from core.constants import PAGE_SIZE, ServiceType
from core.dates import month_bounds
from reports.definitions import BY_KEY, Filters, Result, available, fmt
from reports.xlsx import workbook

PERIODS = [("month", "Month"), ("quarter", "Quarter"), ("year", "Year")]


def period_bounds(period: str, today: dt.date) -> tuple[dt.date, dt.date, str]:
    """Start, end and label of a preset period."""
    if period == "quarter":
        first_month = (today.month - 1) // 3 * 3 + 1
        start = today.replace(month=first_month, day=1)
        return start, today, f"Q{(first_month - 1) // 3 + 1} {today.year} to date"
    if period == "year":
        return today.replace(month=1, day=1), today, f"{today.year} to date"
    start, end = month_bounds(today)
    return start, end, today.strftime("%B %Y")


def read_filters(request: HttpRequest) -> tuple[Filters, str]:
    """Filters from the query string; custom dates win over the period preset."""
    g = request.GET
    today = timezone.localdate()
    period = g.get("period", "month")
    start, end, label = period_bounds(period, today)
    s, e = parse_date(g.get("start") or ""), parse_date(g.get("end") or "")
    if s or e:
        period = "custom"
        start, end = s or start, e or end
        if end < start:
            start, end = end, start
        label = f"{start:%d %b %Y} – {end:%d %b %Y}"
    employee = (
        get_user_model().objects.filter(pk=g.get("employee")).first() if g.get("employee") else None
    )
    service = g.get("service", "") if g.get("service") in ServiceType.values else ""
    return Filters(start, end, service, employee, label), period


def filter_summary(report: Any, f: Filters, result: Result) -> str:
    """Human-readable filters, printed on screen, in Excel and on the PDF (FR-070)."""
    parts = [f.label if report.periodic else f"As of {f.end:%d %b %Y}"]
    if f.service:
        parts.append(str(dict(ServiceType.choices)[f.service]))
    if f.employee:
        parts.append(str(f.employee))
    return " · ".join(parts)


class ReportIndexView(LoginRequiredMixin, View):
    """Open the first report the user may see."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Redirect."""
        reports = available(request.user)
        if not reports:
            raise Http404
        return redirect("reports:report", key=reports[0].key)


class ReportView(LoginRequiredMixin, View):
    """One report; `?format=xlsx` downloads Excel; the print route renders the PDF layout."""

    print_mode = False

    def get(self, request: HttpRequest, key: str) -> HttpResponse:
        """Compute and render."""
        report = BY_KEY.get(key)
        if report is None or not report.allowed(request.user):
            raise Http404
        filters, period = read_filters(request)
        result = report.build(request.user, filters)
        summary = filter_summary(report, filters, result)
        if request.GET.get("format") == "xlsx":
            return self._excel(request, report, result, summary)
        bar_values = [r.cells[result.bar_col] or 0 for r in result.rows]
        top = max((v for v in bar_values if v is not None), default=0) or 1
        bars = [
            {
                "label": r.cells[0],
                "value": fmt(r.cells[result.bar_col], result.columns[result.bar_col].kind),
                "raw": r.cells[result.bar_col] or 0,
                "max": top,
                "url": r.url,
            }
            for r in result.rows[:12]
        ]
        query = request.GET.copy()
        query.pop("format", None)
        query.pop("page", None)
        ctx: dict[str, Any] = {
            "report": report,
            "reports": available(request.user),
            "result": result,
            "rows": [
                {
                    "url": r.url,
                    "cells": [
                        (fmt(v, c.kind), c.kind)
                        for v, c in zip(r.cells, result.columns, strict=True)
                    ],
                }
                for r in result.rows
            ],
            "total": (
                [
                    (fmt(v, c.kind) if v is not None else "", c.kind)
                    for v, c in zip(result.total, result.columns, strict=True)
                ]
                if result.total and result.rows
                else None
            ),
            "tiles": [(label, fmt(value, kind), kind) for label, value, kind in result.tiles],
            "bars": bars,
            "filters": filters,
            "period": period,
            "periods": PERIODS,
            "summary": summary,
            "query": query.urlencode(),
            "services": ServiceType.choices,
            "employees": get_user_model()
            .objects.filter(is_active=True, role__isnull=False)
            .order_by("full_name"),
            "usable": [f for f in report.filters if f not in result.ignored],
            "generated": timezone.localtime(),
        }
        # On screen the table shows ten rows a page; the total row and the print keep them all.
        ctx["rows_page"] = Paginator(ctx["rows"], PAGE_SIZE).get_page(request.GET.get("page"))
        ctx["filtered"] = any(request.GET.get(k) for k in ("start", "end", "service", "employee"))
        template = "reports/print.html" if self.print_mode else "reports/report.html"
        if self.print_mode:
            record(request.user, AuditAction.EXPORT, f"{report.key}.pdf")
        return render(request, template, ctx)

    def _excel(
        self, request: HttpRequest, report: Any, result: Result, summary: str
    ) -> HttpResponse:
        rows: list[list[Any]] = [
            [report.name],
            [summary],
            [f"Generated {timezone.localtime():%d %b %Y %H:%M}"],
            [],
        ]
        rows.append([c.label for c in result.columns])
        header = len(rows) - 1
        for r in result.rows:
            rows.append(
                [_excel_value(v, c.kind) for v, c in zip(r.cells, result.columns, strict=True)]
            )
        bold = {0, header}
        if result.total and result.rows:
            rows.append(
                [_excel_value(v, c.kind) for v, c in zip(result.total, result.columns, strict=True)]
            )
            bold.add(len(rows) - 1)
        for note in result.notes:
            rows.append([note])
        filename = f"{report.key}-{timezone.localdate():%Y%m%d}.xlsx"
        record(request.user, AuditAction.EXPORT, filename)
        response = HttpResponse(
            workbook(rows, bold, report.name),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


def _excel_value(value: Any, kind: str) -> Any:
    if value is None:
        return ""
    if kind == "date" and hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return value


def report_url(key: str) -> str:
    """Link used by the menu and tests."""
    return reverse("reports:report", args=[key])
