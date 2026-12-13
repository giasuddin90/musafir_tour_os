"""CRM reports for managers and the owner: an employee report and a lead report."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode

from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View

from core.dates import period_presets
from core.mixins import ModulePermissionRequiredMixin
from crm import reports

# Open to staff who manage leads (`crm.assign_lead`: the owner and sales managers); the figures
# follow their CRM data level, so a manager sees their team.
REPORT_PERMS = ("crm.view_lead", "crm.assign_lead")


class CrmReportView(ModulePermissionRequiredMixin, View):
    """`/crm/report/` opens the employee report, keeping any filters in the query."""

    permission_required = REPORT_PERMS

    def get(self, request: HttpRequest) -> HttpResponse:
        """Redirect to the employee report."""
        url, query = reverse("crm:report-employees"), request.GET.urlencode()
        return redirect(f"{url}?{query}" if query else url)


class _ReportPage(ModulePermissionRequiredMixin, View):
    """Shared filters and rendering of the two CRM report pages."""

    permission_required = REPORT_PERMS
    template_name = ""
    builder: Callable[..., reports.CrmReport]

    def get(self, request: HttpRequest) -> HttpResponse:
        """Read the filters, build the report and render it."""
        today = timezone.localdate()
        filters = reports.filters_from_query(request.GET, today)
        report = type(self).builder(request.user, filters)
        return render(request, self.template_name, self.context(report, filters, today))

    def context(self, report: reports.CrmReport, filters: Any, today: Any) -> dict[str, Any]:
        """Template context: the report, period presets, filter choices, standard-report query."""
        # The standard reports take the same dates and service (not the channel).
        report_query = urlencode(
            {
                k: v
                for k, v in {
                    "start": filters.start,
                    "end": filters.end,
                    "service": filters.service,
                }.items()
                if v
            }
        )
        return {
            "report": report,
            "presets": period_presets(today),
            "start": filters.start,
            "end": filters.end,
            "report_query": report_query,
            **reports.filter_choices(),
        }


class EmployeeReportView(_ReportPage):
    """One row per salesperson: leads, wins, losses, reply time and follow-ups."""

    template_name = "crm/report_employees.html"
    builder = staticmethod(reports.build_team)


class LeadReportView(_ReportPage):
    """Pipeline now, loss reasons, channels and services."""

    template_name = "crm/report_leads.html"
    builder = staticmethod(reports.build_leads)
