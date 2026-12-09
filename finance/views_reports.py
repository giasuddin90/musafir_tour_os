"""Expense report and profit & loss pages, drill-down, print and CSV (FR-055b, FR-057)."""

from __future__ import annotations

import datetime as dt
from typing import Any
from urllib.parse import urlencode

from django.http import Http404, HttpRequest, HttpResponse, StreamingHttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views import View

from audit.constants import AuditAction
from audit.services import record
from company.models import Branch
from core.dates import month_bounds
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from finance import reports
from finance.models import ExpenseCategory, MoneyAccount


def period(request: HttpRequest) -> tuple[dt.date, dt.date]:
    """`start`/`end` from the query string; default: this month."""
    start, end = month_bounds(timezone.localdate())
    s = parse_date(request.GET.get("start", "") or "")
    e = parse_date(request.GET.get("end", "") or "")
    return (s or start, e or end)


def _branch(request: HttpRequest) -> Any:
    return (
        Branch.objects.filter(pk=request.GET.get("branch")).first()
        if request.GET.get("branch")
        else None
    )


def csv_response(report: Any, filename: str, user: Any) -> StreamingHttpResponse:
    """Stream a CSV and audit the export."""
    record(user, AuditAction.EXPORT, filename)
    response = StreamingHttpResponse(reports.to_csv(report), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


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
            branch=_branch(request),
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
        )
        if g.get("format") == "csv":
            return csv_response(report, f"expense-report-{start}-{end}.csv", request.user)
        template = (
            "finance/print/expense_report.html"
            if self.print_mode
            else "finance/expense_report.html"
        )
        months_max = max([m[1] for m in report.months] + [1])
        branch = _branch(request)
        return render(
            request,
            template,
            {
                "report": report,
                "page_obj": report.page,
                "branches": Branch.objects.all(),
                "categories": ExpenseCategory.objects.all(),
                "accounts": MoneyAccount.objects.all(),
                "months_max": months_max,
                "branch": branch,
                "presets": reports.period_presets(timezone.localdate()),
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
            pl = reports.profit_and_loss(start, end, request.user, branch=_branch(request))
        except DomainError as err:
            raise Http404 from err
        if request.GET.get("format") == "csv":
            return csv_response(pl, f"profit-loss-{start}-{end}.csv", request.user)
        template = (
            "finance/print/profit_loss.html" if self.print_mode else "finance/profit_loss.html"
        )
        # The drill-down links share the period and branch; built once, not per row.
        rows_query = {"start": start.isoformat(), "end": end.isoformat()}
        if pl.branch is not None:
            rows_query["branch"] = str(pl.branch.pk)
        return render(
            request,
            template,
            {
                "pl": pl,
                "branches": Branch.objects.all(),
                "start": start,
                "end": end,
                "presets": reports.period_presets(timezone.localdate()),
                "rows_query": urlencode(rows_query),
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
                branch=_branch(request),
            )
        except DomainError as err:
            raise Http404 from err
        total = sum((r.amount for r in rows), 0)
        page = Paginator(rows, 50).get_page(request.GET.get("page"))
        figure, key = request.GET.get("figure", ""), request.GET.get("key", "")
        figure_label, key_label = reports.figure_title(figure, key)
        back_query = {"start": start.isoformat(), "end": end.isoformat()}
        if request.GET.get("branch"):
            back_query["branch"] = request.GET["branch"]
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
