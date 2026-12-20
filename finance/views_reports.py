"""Expense report and profit & loss pages, drill-down, print and CSV (FR-055b, FR-057)."""

from __future__ import annotations

import datetime as dt
from typing import Any
from urllib.parse import urlencode

from django.http import Http404, HttpRequest, HttpResponse, StreamingHttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.dateparse import parse_date
from django.views import View

from audit.constants import AuditAction
from audit.services import record
from core.charts import chart_rows, column_data, pie_data
from core.constants import PAGE_SIZE
from core.dates import add_months, month_bounds, period_presets
from core.exceptions import DomainError
from core.money import ZERO
from core.mixins import ModulePermissionRequiredMixin
from finance import reports
from finance.models import ExpenseCategory, MoneyAccount


def period(request: HttpRequest) -> tuple[dt.date, dt.date]:
    """`start`/`end` from the query string; default: this month."""
    start, end = month_bounds(timezone.localdate())
    s = parse_date(request.GET.get("start", "") or "")
    e = parse_date(request.GET.get("end", "") or "")
    return (s or start, e or end)


def csv_response(report: Any, filename: str, user: Any) -> StreamingHttpResponse:
    """Stream a CSV and audit the export."""
    record(user, AuditAction.EXPORT, filename)
    response = StreamingHttpResponse(reports.to_csv(report), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def month_columns(
    months: list[tuple[dt.date, Any]], start: dt.date, end: dt.date
) -> dict[str, Any]:
    """Monthly taka figures as columns, the months that overlap the report's period marked, so
    the chart points at the figures the tables beside it add up."""
    return column_data(
        [(date_format(m, "M Y"), t) for m, t in months],
        money=True,
        marked=[m <= end and add_months(m, 1) > start for m, _t in months],
    )


def chart_context(**charts: dict[str, Any]) -> dict[str, Any]:
    """Each chart's data as `<name>_chart` and its text rows as `<name>_rows`."""
    context: dict[str, Any] = {}
    for name, data in charts.items():
        context[f"{name}_chart"] = data
        context[f"{name}_rows"] = chart_rows(data)
    return context


class ExpenseReportView(ModulePermissionRequiredMixin, View):
    """Expense report; `&format=csv` downloads; `/print/` prints."""

    permission_required = "finance.view_expense"
    print_mode = False

    def get(self, request: HttpRequest) -> HttpResponse | StreamingHttpResponse:
        """Report."""
        start, end = period(request)
        g = request.GET
        report = reports.expense_report(
            start,
            end,
            request.user,
            category=(
                ExpenseCategory.objects.filter(pk=g.get("category")).first()
                if g.get("category")
                else None
            ),
            account=(
                MoneyAccount.objects.filter(pk=g.get("account")).first()
                if g.get("account")
                else None
            ),
            owner=g.get("owner") or None,
            page=g.get("page"),
            per_page=50 if self.print_mode else PAGE_SIZE,
        )
        if g.get("format") == "csv":
            return csv_response(report, f"expense-report-{start}-{end}.csv", request.user)
        template = (
            "finance/print/expense_report.html"
            if self.print_mode
            else "finance/expense_report.html"
        )
        months_max = max([m[1] for m in report.months] + [1])
        # Chart data only for the screen page: the print view keeps the tables and bars as text.
        charts = (
            {}
            if self.print_mode
            else chart_context(
                category=pie_data(
                    [(str(r.category), r.total) for r in report.categories], money=True
                ),
                months=month_columns(report.months, start, end),
            )
        )
        return render(
            request,
            template,
            {
                "report": report,
                "page_obj": report.page,
                "categories": ExpenseCategory.objects.all(),
                "accounts": MoneyAccount.objects.all(),
                "months_max": months_max,
                "presets": period_presets(timezone.localdate()),
                "filtered": any(g.get(k) for k in ("start", "end", "category", "account", "owner")),
                **charts,
            },
        )


class ProfitLossView(ModulePermissionRequiredMixin, View):
    """Profit & loss with comparison column, VAT note and vendor-cost-missing warning."""

    permission_required = "finance.view_profit_loss"
    print_mode = False

    def get(self, request: HttpRequest) -> HttpResponse | StreamingHttpResponse:
        """Statement."""
        start, end = period(request)
        try:
            pl = reports.profit_and_loss(start, end, request.user)
        except DomainError as err:
            raise Http404 from err
        if request.GET.get("format") == "csv":
            return csv_response(pl, f"profit-loss-{start}-{end}.csv", request.user)
        template = (
            "finance/print/profit_loss.html" if self.print_mode else "finance/profit_loss.html"
        )
        charts = (
            {}
            if self.print_mode
            else chart_context(
                sales=pie_data(
                    # Refunds can leave a service below zero; a pie has no negative slice.
                    [
                        (str(label), max(pl.current.sales.get(st, ZERO), ZERO))
                        for st, label in pl.service_rows
                    ],
                    money=True,
                ),
                net=month_columns(reports.monthly_net_profit(end), start, end),
            )
        )
        # The drill-down links share the period; built once, not per row.
        rows_query = {"start": start.isoformat(), "end": end.isoformat()}
        return render(
            request,
            template,
            {
                "pl": pl,
                "start": start,
                "end": end,
                "presets": period_presets(timezone.localdate()),
                "rows_query": urlencode(rows_query),
                "filtered": bool(request.GET.get("start") or request.GET.get("end")),
                **charts,
            },
        )


class ProfitLossRowsView(ModulePermissionRequiredMixin, View):
    """Records behind one figure, with their total."""

    permission_required = "finance.view_profit_loss"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Drill-down."""
        from django.core.paginator import Paginator

        start, end = period(request)
        try:
            rows = reports.profit_and_loss_rows(
                request.GET.get("figure", ""),
                request.GET.get("key", ""),
                start,
                end,
                request.user,
            )
        except DomainError as err:
            raise Http404 from err
        total = sum((r.amount for r in rows), 0)
        page = Paginator(rows, PAGE_SIZE).get_page(request.GET.get("page"))
        figure, key = request.GET.get("figure", ""), request.GET.get("key", "")
        figure_label, key_label = reports.figure_title(figure, key)
        back_query = {"start": start.isoformat(), "end": end.isoformat()}
        return render(
            request,
            "finance/profit_loss_rows.html",
            {
                "page_obj": page,
                "total": total,
                "start": start,
                "end": end,
                "figure": request.GET.get("figure"),
                "key": request.GET.get("key"),
                "figure_label": figure_label,
                "key_label": key_label,
                "back_query": urlencode(back_query),
            },
        )
