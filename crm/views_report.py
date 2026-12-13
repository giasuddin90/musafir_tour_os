"""CRM report page: lead flow and team performance for managers and the owner."""

from __future__ import annotations

from urllib.parse import urlencode

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views import View

from core.dates import period_presets
from core.mixins import ModulePermissionRequiredMixin
from crm import reports


class CrmReportView(ModulePermissionRequiredMixin, View):
    """Period figures, right-now figures, team table, pipeline, channels, services, loss reasons.

    Open to staff who manage leads (`crm.assign_lead`: the owner and sales managers); the figures
    follow their CRM data level, so a manager sees their team.
    """

    permission_required = ("crm.view_lead", "crm.assign_lead")

    def get(self, request: HttpRequest) -> HttpResponse:
        """Read the filters, build the report and render it."""
        today = timezone.localdate()
        filters = reports.filters_from_query(request.GET, today)
        report = reports.build(request.user, filters)
        # The standard reports take the same dates, branch and service (not the channel).
        report_query = urlencode(
            {
                k: v
                for k, v in {
                    "start": filters.start,
                    "end": filters.end,
                    "branch": getattr(filters.branch, "pk", ""),
                    "service": filters.service,
                }.items()
                if v
            }
        )
        return render(
            request,
            "crm/report.html",
            {
                "report": report,
                "presets": period_presets(today),
                "start": filters.start,
                "end": filters.end,
                "report_query": report_query,
                **reports.filter_choices(),
            },
        )
