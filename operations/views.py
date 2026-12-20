"""Operations pages: Bookings & tickets (OP-02), service / visa cases (VS-03), tasks, travel calendar."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.views import View

from core.constants import PAGE_SIZE, ServiceType
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from operations import services
from operations.constants import (
    BOOKING_GROUPS,
    BOOKING_TONE,
    SERVICE_ICONS,
    STAGES,
    VOUCHER_TITLES,
    BookingStatus,
    CaseStatus,
    DocStatus,
    TaskStatus,
)
from operations.forms import (
    AddDocumentForm,
    BookingDetailsForm,
    CaseDetailsForm,
    ChecklistTemplateForm,
    DocumentUploadForm,
    IssueTicketForm,
    SegmentForm,
    TaskForm,
)
from operations.models import CaseDocument, ChecklistTemplate, ServiceCase, Task

BOOKING_SERVICES = [
    (ServiceType.AIR_TICKET, "Air tickets"),
    ("", "All bookings"),
    (ServiceType.TOUR, "Tour packages"),
    (ServiceType.HOTEL, "Hotel vouchers"),
    (ServiceType.HAJJ_UMRAH, "Hajj & Umrah"),
]
BOOKING_FILTERS = [
    ("all", "All"),
    ("hold", "On hold"),
    ("issued", "Issued"),
    ("changes", "Reissue & refund"),
    ("closed", "Closed"),
]


def _safe_next(request: HttpRequest, fallback: str) -> HttpResponse:
    nxt = request.POST.get("next", "")
    if nxt.startswith("/") and not nxt.startswith("//"):
        return redirect(nxt)
    return redirect(fallback)


def scoped_case(request: HttpRequest, pk: Any) -> ServiceCase:
    """A case inside the user's OPERATIONS scope (others 404)."""
    return get_object_or_404(
        ServiceCase.objects.visible_to(request.user).select_related(
            "customer",
            "traveller",
            "owner",
            "assigned_to",
            "invoice_line__invoice",
            "invoice_line__vendor",
            "checklist",
        ),
        pk=pk,
    )


# --------------------------------------------------------------------------- bookings (OP-02)


def _route(case: ServiceCase) -> tuple[str, str]:
    """('DAC → DXB', 'Emirates EK 583') from segments, falling back to the line details."""
    segments = list(case.segments.all())
    details = case.invoice_line.details or {}
    airline = details.get("airline", "")
    if segments:
        first, last = segments[0], segments[-1]
        round_trip = len(segments) > 1 and last.destination == first.origin
        route = f"{first.origin} {'⇄' if round_trip else '→'} {first.destination if round_trip else last.destination}"
        return route, f"{airline} {first.flight_no}".strip()
    route = details.get("route", "") or details.get("hotel", "") or details.get("package", "")
    return (
        _tidy_route(str(route)) if case.service_type == ServiceType.AIR_TICKET else str(route)
    ), airline


def _booking_row(case: ServiceCase) -> dict[str, Any]:
    line = case.invoice_line
    amounts = line.amounts
    travellers = list(line.travellers.all())
    pax = travellers[0].full_name if travellers else case.customer.name
    note = []
    if len(travellers) > 1:
        note.append(f"{len(travellers)} travellers")
    elif line.quantity > 1:
        note.append(f"{line.quantity} travellers")
    if travellers and case.customer.name != pax:
        note.append(case.customer.name)
    route, flight = _route(case)
    segments = list(case.segments.all())
    departs = segments[0].departs_at if segments else case.travel_date
    if case.service_type == ServiceType.AIR_TICKET:
        status = services.booking_status(case)
        label, tone = str(BookingStatus(status).label), BOOKING_TONE[BookingStatus(status)]
    else:
        status = "closed" if not case.is_open else "open"
        label, tone = case.stage_label if case.is_open else _("Closed"), (
            "info" if case.is_open else "neutral"
        )
    return {
        "case": case,
        "pnr": line.pnr or case.number,
        "pax": pax,
        "pax_note": " · ".join(note) or line.description,
        "route": route or line.description,
        "flight": flight,
        "departs": departs,
        "status": status,
        "label": label,
        "tone": tone,
        "fare": amounts.current_total,
        "amounts": amounts,
        "markup": amounts.current_total - amounts.current_vendor_cost,
        "segments": segments,
        "reissue_count": len(line.reissues.all()),
    }


def _group_of(status: str) -> str:
    for group, statuses in BOOKING_GROUPS.items():
        if status in statuses:
            return group
    return "closed" if status == "closed" else "issued"


class BookingsView(ModulePermissionRequiredMixin, View):
    """Hold a PNR, issue before the time limit, and start reissues and refunds from one place."""

    permission_required = "operations.view_servicecase"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List with status filter, search and a detail panel for `?selected=`."""
        from sales.models import LineRefund

        g = request.GET
        service = g.get("service", ServiceType.AIR_TICKET)
        if service not in dict(BOOKING_SERVICES):
            service = ServiceType.AIR_TICKET
        current_filter = g.get("filter", "all")
        qs = services.bookings_queryset(request.user, service, g.get("q", "")).prefetch_related(
            "invoice_line__expenses"
        )
        rows = [_booking_row(case) for case in qs[:300]]
        counts = {key: 0 for key, _label in BOOKING_FILTERS}
        for row in rows:
            counts["all"] += 1
            group = (
                _group_of(row["status"])
                if service == ServiceType.AIR_TICKET
                else ("closed" if row["status"] == "closed" else "issued")
            )
            row["group"] = group
            counts[group] = counts.get(group, 0) + 1
        shown = [r for r in rows if current_filter == "all" or r["group"] == current_filter]
        page = Paginator(shown, PAGE_SIZE).get_page(g.get("page"))
        selected = None
        if g.get("selected"):
            selected = next((r for r in rows if str(r["case"].pk) == g["selected"]), None)
            if selected is None:
                case = get_object_or_404(
                    qs.model.objects.visible_to(request.user), pk=g["selected"]
                )
                selected = _booking_row(
                    services.bookings_queryset(request.user, case.service_type).get(pk=case.pk)
                )
        elif page.object_list:
            selected = page.object_list[0]
        ctx: dict[str, Any] = {
            "rows": page.object_list,
            "page_obj": page,
            "paginator": page.paginator,
            "filters": [(key, label, counts.get(key, 0)) for key, label in BOOKING_FILTERS],
            "current_filter": current_filter,
            "services": BOOKING_SERVICES,
            "service": service,
            "sel": selected,
            "stats": self._stats(request, rows),
            "can_change": request.user.has_perm("operations.change_servicecase"),
            "can_cost": request.user.has_perm("sales.view_cost_price"),
            # Air tickets and every status are the defaults, so only a change from them is a filter.
            "filtered": bool(
                (g.get("q") or "").strip()
                or current_filter != "all"
                or service != ServiceType.AIR_TICKET
            ),
        }
        if selected is not None and selected["case"].service_type == ServiceType.AIR_TICKET:
            case = selected["case"]
            line = case.invoice_line
            ctx.update(
                {
                    "details_form": BookingDetailsForm(
                        initial={
                            "pnr": line.pnr,
                            "time_limit": (
                                timezone.localtime(case.time_limit) if case.time_limit else None
                            ),
                        }
                    ),
                    "issue_form": IssueTicketForm(),
                    "segment_form": SegmentForm(),
                    "refund": next(iter(line.refunds.all()), None),
                    "pending_refund": LineRefund.objects.filter(
                        line=line, status="REQUESTED"
                    ).first(),
                    "reissues": list(line.reissues.all()),
                    "time_left": (case.time_limit - timezone.now()) if case.time_limit else None,
                }
            )
        return render(request, "operations/bookings.html", ctx)

    def _stats(self, request: HttpRequest, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        from core.money import ZERO

        today = timezone.localdate()
        month_start = today.replace(day=1)
        air = [r for r in rows if r["case"].service_type == ServiceType.AIR_TICKET]
        holds = [r for r in air if r["status"] == BookingStatus.HOLD]
        expiring = [
            r
            for r in holds
            if r["case"].time_limit and timezone.localtime(r["case"].time_limit).date() <= today
        ]
        issued = [
            r
            for r in air
            if r["status"] == BookingStatus.ISSUED
            and r["case"].invoice_line.invoice.issue_date >= month_start
        ]
        changes = [r for r in air if r["status"] == BookingStatus.REFUND_REQUESTED]
        stats = [
            {
                "label": _("On hold"),
                "value": len(holds),
                "note": (
                    (_("%(n)s due today or passed") % {"n": len(expiring)})
                    if expiring
                    else (_("Issue before the time limit") if holds else _("Nothing waiting"))
                ),
                "tone": "danger" if expiring else ("accent" if holds else "success"),
                "icon": "hourglass-split",
                "filter": "hold",
                "due": bool(expiring),
            },
            {
                "label": _("Issued this month"),
                "value": len(issued),
                "note": _("%(amount)s sold")
                % {"amount": _bdt(sum((r["fare"] for r in issued), ZERO))},
                "tone": "success",
                "icon": "ticket-perforated",
                "filter": "issued",
            },
            {
                "label": _("Refunds open"),
                "value": len(changes),
                "note": _("Needs a manager") if changes else _("None waiting"),
                "tone": "info" if changes else "neutral",
                "icon": "arrow-counterclockwise",
                "filter": "changes",
                "due": bool(changes),
            },
        ]
        if request.user.has_perm("sales.view_cost_price"):
            from vendors.services import dues

            air_dues = [d for d in dues() if d.line.service_type == ServiceType.AIR_TICKET]
            owed = sum((d.remaining for d in air_dues), ZERO)
            note = (
                _("Next due %(d)s") % {"d": date_format(air_dues[0].due_date, "j M Y")}
                if air_dues
                else _("All paid")
            )
            stats.append(
                {
                    "label": _("Owed to airlines"),
                    "value": _bdt(owed),
                    "note": note,
                    "tone": "danger" if owed else "success",
                    "icon": "building",
                    "url": (
                        reverse("vendors:dues")
                        if request.user.has_perm("vendors.view_vendor")
                        else ""
                    ),
                }
            )
        else:
            stats.append(
                {
                    "label": _("Departing in 7 days"),
                    "value": sum(
                        1
                        for r in air
                        if r["departs"]
                        and today
                        <= (
                            timezone.localtime(r["departs"]).date()
                            if isinstance(r["departs"], dt.datetime)
                            else r["departs"]
                        )
                        <= today + dt.timedelta(days=7)
                    ),
                    "note": _("Issued and on hold"),
                    "tone": "info",
                    "icon": "airplane",
                }
            )
        return stats


def _bdt(value: Any) -> str:
    from core.money import format_bdt

    return format_bdt(value)


AIRPORT_ROUTE = re.compile(r"^[A-Z]{3}(\s*[-–]\s*[A-Z]{3})+$")


def _tidy_route(route: str) -> str:
    """'DAC-MAA-DAC' or 'DAC–DOH' as 'DAC → MAA → DAC', like routes built from flights.

    Anything that is not a plain list of airport codes (a hotel or package name) stays as it is.
    """
    route = route.strip()
    if not AIRPORT_ROUTE.match(route):
        return route
    return " → ".join(code.strip() for code in re.split(r"[-–]", route))


class BookingActionView(ModulePermissionRequiredMixin, View):
    """Issue, release, update details or add a flight (`action` in the URL)."""

    permission_required = "operations.change_servicecase"

    def post(self, request: HttpRequest, pk: Any, action: str) -> HttpResponse:
        """Run the action and return to the bookings page with the booking selected."""
        case = scoped_case(request, pk)
        back = f"{reverse('operations:bookings')}?selected={case.pk}"
        try:
            if action == "issue":
                ticket_form = IssueTicketForm(request.POST)
                if not ticket_form.is_valid():
                    raise DomainError("TICKET_NO_REQUIRED", _("Enter the e-ticket number."))
                services.issue_ticket(case, ticket_form.cleaned_data["ticket_no"], request.user)
                messages.success(request, _("Ticket issued."))
            elif action == "release":
                services.release_hold(case, request.user)
                messages.success(
                    request,
                    _(
                        "Hold released. Cancel or refund the invoice line if the customer will not travel."
                    ),
                )
            elif action == "details":
                details_form = BookingDetailsForm(request.POST)
                if not details_form.is_valid():
                    raise DomainError("INVALID", _("Check the PNR and time limit."))
                details = details_form.cleaned_data
                services.set_booking_details(
                    case, details["pnr"], details["time_limit"], request.user
                )
                messages.success(request, _("Booking updated."))
            elif action == "segment":
                if not request.user.has_perm("operations.add_flightsegment"):
                    raise Http404
                segment_form = SegmentForm(request.POST)
                if not segment_form.is_valid():
                    raise DomainError(
                        "INVALID", _("Enter from, to, flight number and departure time.")
                    )
                services.add_segment(case, segment_form.cleaned_data, request.user)
                messages.success(request, _("Flight added."))
            elif action == "segment-delete":
                if not request.user.has_perm("operations.delete_flightsegment"):
                    raise Http404
                case.segments.filter(pk=request.POST.get("segment") or 0).delete()
                messages.success(request, _("Flight removed."))
            else:
                raise Http404
        except DomainError as err:
            messages.error(request, err.message)
        return redirect(back)


# --------------------------------------------------------------------------- cases (VS-03)


class CaseListView(ModulePermissionRequiredMixin, View):
    """Service cases; Visa by default (the "Visa cases" menu).

    Figure cards that filter, the filter bar (as on the expense list) and the case rows.
    """

    permission_required = "operations.view_servicecase"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Filtered list."""
        g = request.GET
        service = g.get("service", ServiceType.VISA)
        status = g.get("status", CaseStatus.OPEN)
        when = g.get("when", "")
        if when not in services.CASE_WHEN:
            when = ""
        qs = (
            ServiceCase.objects.visible_to(request.user)
            .select_related("customer", "assigned_to", "traveller", "invoice_line")
            .annotate(
                doc_total=Count("documents", filter=Q(documents__is_mandatory=True), distinct=True),
                doc_ok=Count(
                    "documents",
                    filter=Q(documents__is_mandatory=True, documents__status=DocStatus.VERIFIED),
                    distinct=True,
                ),
            )
        )
        if service:
            qs = qs.filter(service_type=service)
        if status:
            qs = qs.filter(status=status)
        if g.get("stage"):
            qs = qs.filter(stage=g["stage"])
        if g.get("mine"):
            qs = qs.filter(assigned_to=request.user)
        qs = services.cases_when(qs, when)
        q = (g.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(number__icontains=q)
                | Q(customer__name__icontains=q)
                | Q(title__icontains=q)
                | Q(country__icontains=q)
                | Q(reference__icontains=q)
            )
        qs = qs.order_by("appointment_at", "travel_date", "-created_at")
        page = Paginator(qs, PAGE_SIZE).get_page(g.get("page"))
        page.object_list = list(page.object_list)
        for case in page.object_list:
            case.link = _case_url(case)
            case.icon = SERVICE_ICONS.get(case.service_type, "folder2")
        service_choices = [(code, label) for code, label in ServiceType.choices if code in STAGES]
        return render(
            request,
            "operations/case_list.html",
            {
                "page_obj": page,
                "paginator": page.paginator,
                "service": service,
                "status": status,
                "when": when,
                "service_choices": service_choices,
                "stages": STAGES.get(service, []),
                "summary": services.case_summary(request.user, service),
                # Visa and open cases are the defaults, so only a change from them is a filter.
                "filtered": bool(
                    q
                    or g.get("stage")
                    or g.get("mine")
                    or when
                    or service != ServiceType.VISA
                    or status != CaseStatus.OPEN
                ),
                "now": timezone.now(),
            },
        )


class CaseDetailView(ModulePermissionRequiredMixin, View):
    """Stepper, document checklist, next step, details, tasks and activity."""

    permission_required = "operations.view_servicecase"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Render the case."""
        case = scoped_case(request, pk)
        if case.service_type == ServiceType.AIR_TICKET and not request.GET.get("case"):
            return redirect(f"{reverse('operations:bookings')}?selected={case.pk}")
        documents = list(case.documents.select_related("verified_by"))
        mandatory = [d for d in documents if d.is_mandatory]
        verified = [d for d in mandatory if d.status == DocStatus.VERIFIED]
        index = services.stage_index(case)
        steps = []
        for i, (code, label) in enumerate(case.stages):
            done = i < index or not case.is_open
            current = i == index and case.is_open
            rejected = code == "DECISION" and case.outcome == "REJECTED"
            note = ""
            if code == "DECISION" and case.outcome:
                note = case.get_outcome_display()
            elif code == "SUBMISSION" and case.appointment_at:
                note = timezone.localtime(case.appointment_at).strftime("%d %b")
            elif current:
                note = _("In progress")
            steps.append(
                {
                    "label": label,
                    "done": done and not rejected,
                    "current": current,
                    "rejected": rejected,
                    "note": note,
                    "n": i + 1,
                }
            )
        blocked = ""
        try:
            services._gate(case)
        except DomainError as err:
            blocked = err.message
        can_change = request.user.has_perm("operations.change_servicecase")
        return render(
            request,
            "operations/case_detail.html",
            {
                "case": case,
                "icon": SERVICE_ICONS.get(case.service_type, "folder2"),
                "line": case.invoice_line,
                "steps": steps,
                "documents": documents,
                "doc_total": len(mandatory),
                "doc_ok": len(verified),
                "doc_percent": int(len(verified) * 100 / len(mandatory)) if mandatory else 100,
                "locked": services.documents_locked(case),
                "blocked": blocked,
                "next_hint": _next_hint(case, blocked),
                "advance_label": _advance_label(case),
                "is_decision": case.stage == "DECISION" and not case.outcome and case.is_open,
                "events": case.events.select_related("by")[:15],
                "tasks": case.tasks.select_related("assigned_to").order_by("-status", "due_at"),
                "task_form": TaskForm(
                    initial={"assigned_to": case.assigned_to_id or request.user.pk}
                ),
                "details_form": CaseDetailsForm(instance=case),
                "upload_form": DocumentUploadForm(),
                "add_doc_form": AddDocumentForm(),
                "templates": ChecklistTemplate.objects.filter(
                    service_type=case.service_type, is_active=True
                ),
                "can_change": can_change,
                "now": timezone.now(),
                "show_ids": request.user.has_perm("customers.view_identity_documents"),
                **_voucher_panel(case),
            },
        )


def _voucher_panel(case: ServiceCase) -> dict[str, Any]:
    """The voucher card of the case page, for cases that have one."""
    from sales.forms import SendForm

    if not services.has_voucher(case):
        return {"voucher_title": ""}
    return {"voucher_title": VOUCHER_TITLES[case.service_type], "send_form": SendForm()}


def _next_hint(case: ServiceCase, blocked: str) -> str:
    if not case.is_open:
        return _("This case is closed.")
    if blocked:
        return blocked + " " + _("Tick them as the originals arrive.")
    hints = {
        "INQUIRY": _(
            "Confirm the destination, purpose and travel dates, then share the checklist."
        ),
        "CHECKLIST": _("Send the checklist to the customer and book the appointment."),
        "DOCUMENTS": _("Collect every document on the checklist."),
        "VERIFICATION": _("Every document is verified. Move the case to submission."),
        "SUBMISSION": _("Submit the file, then record the reference and move on to the decision."),
        "DECISION": _("Record the embassy decision. Send the customer an update."),
        "DELIVERY": _("Hand the passport back and close the case."),
    }
    if case.stage == "DELIVERY" and case.outcome == "REJECTED":
        return _("Visa refused. Return the passport and offer a reapplication.")
    return hints.get(case.stage, _("Move the case on when this stage is complete."))


def _advance_label(case: ServiceCase) -> str:
    codes = [c for c, _l in case.stages]
    index = services.stage_index(case)
    if index >= len(codes) - 1:
        return _("Close case")
    return _("Move to %(stage)s") % {"stage": dict(case.stages)[codes[index + 1]].lower()}


class CaseEditView(ModulePermissionRequiredMixin, View):
    """Edit who handles a case, its dates and references, in the expense form style."""

    permission_required = "operations.change_servicecase"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """The form, filled from the case."""
        case = scoped_case(request, pk)
        return self._render(request, case, CaseDetailsForm(instance=case))

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save and go back to the case, or show the form again with its errors."""
        case = scoped_case(request, pk)
        # A fresh copy for the form, so a failed save doesn't change the case shown in the header.
        form = CaseDetailsForm(request.POST, instance=ServiceCase.objects.get(pk=case.pk))
        if not form.is_valid():
            return self._render(request, case, form)
        services.update_case(case, form.cleaned_data, request.user)
        messages.success(request, _("Case details saved."))
        return redirect(_case_url(case))

    def _render(self, request: HttpRequest, case: ServiceCase, form: Any) -> HttpResponse:
        return render(
            request,
            "operations/case_form.html",
            {"case": case, "form": form, "back_url": _case_url(case)},
        )


def _case_url(case: ServiceCase) -> str:
    """The case page; air tickets need `?case=1`, or they open on the bookings page."""
    url = reverse("operations:case-detail", args=[case.pk])
    return f"{url}?case=1" if case.service_type == ServiceType.AIR_TICKET else url


class CaseActionView(ModulePermissionRequiredMixin, View):
    """advance / decide / close / reopen / details / note / update / checklist / task."""

    permission_required = "operations.change_servicecase"

    def post(self, request: HttpRequest, pk: Any, action: str) -> HttpResponse:
        """Run and come back."""
        case = scoped_case(request, pk)
        back = reverse("operations:case-detail", args=[case.pk])
        try:
            if action == "advance":
                services.advance(case, request.user)
                messages.success(request, _("Case moved on: %(s)s.") % {"s": case.stage_label})
            elif action == "decide":
                services.decide(case, request.POST.get("decision") == "approve", request.user)
                messages.success(request, _("Decision recorded."))
            elif action == "reopen":
                services.reopen_case(case, request.user)
            elif action == "details":
                form = CaseDetailsForm(request.POST, instance=ServiceCase.objects.get(pk=case.pk))
                if not form.is_valid():
                    raise DomainError(
                        "INVALID", "; ".join(e for errs in form.errors.values() for e in errs)
                    )
                services.update_case(case, form.cleaned_data, request.user)
                messages.success(request, _("Case details saved."))
            elif action == "note":
                text = (request.POST.get("text") or "").strip()
                if text:
                    services.log(case, text, request.user)
            elif action == "update":
                services.send_update(case, request.user)
                messages.success(request, _("Update sent to the customer."))
            elif action == "checklist":
                template = get_object_or_404(ChecklistTemplate, pk=request.POST.get("template"))
                added = services.attach_checklist(case, template, request.user)
                messages.success(request, _("%(n)s document(s) added.") % {"n": added})
            elif action == "add-document":
                document_form = AddDocumentForm(request.POST)
                if not document_form.is_valid():
                    raise DomainError("INVALID", _("Name the document."))
                d = document_form.cleaned_data
                services.add_document(case, d["name"], d["rule"], d["is_mandatory"], request.user)
            elif action == "task":
                if not request.user.has_perm("operations.add_task"):
                    raise Http404
                task_form = TaskForm(request.POST)
                if not task_form.is_valid():
                    raise DomainError("INVALID", _("Give the task a title, due time and person."))
                services.create_task({**task_form.cleaned_data, "case": case}, request.user)
                messages.success(request, _("Task added."))
            else:
                raise Http404
        except DomainError as err:
            messages.error(request, err.message)
        return _safe_next(request, back)


class DocumentActionView(ModulePermissionRequiredMixin, View):
    """Upload a copy or tick / untick a checklist document."""

    permission_required = "operations.change_casedocument"

    def post(self, request: HttpRequest, pk: Any, doc: int, action: str) -> HttpResponse:
        """Upload or verify."""
        case = scoped_case(request, pk)
        document = get_object_or_404(CaseDocument, pk=doc, case=case)
        try:
            if action == "upload":
                form = DocumentUploadForm(request.POST, request.FILES)
                if not form.is_valid():
                    raise DomainError(
                        "INVALID",
                        "; ".join(str(e) for e in form.errors.get("file", [_("Choose a file.")])),
                    )
                services.upload_document(document, form.cleaned_data["file"], request.user)
            elif action == "verify":
                services.set_verified(document, request.POST.get("verified") == "1", request.user)
            else:
                raise Http404
        except DomainError as err:
            messages.error(request, err.message)
        return redirect(f"{reverse('operations:case-detail', args=[case.pk])}#docs-h")


class DocumentFileView(ModulePermissionRequiredMixin, View):
    """Serve an uploaded checklist document (identity documents need the identity permission)."""

    permission_required = "operations.view_casedocument"

    def get(self, request: HttpRequest, pk: Any, doc: int) -> FileResponse:
        """Stream the file."""
        case = scoped_case(request, pk)
        document = get_object_or_404(CaseDocument, pk=doc, case=case)
        if not document.file:
            raise Http404
        if "passport" in document.name.lower() and not request.user.has_perm(
            "customers.view_identity_documents"
        ):
            raise Http404
        try:
            handle = document.file.open("rb")
        except FileNotFoundError as err:
            raise Http404 from err
        return FileResponse(
            handle, filename=document.original_name or document.file.name.rsplit("/", 1)[-1]
        )


# --------------------------------------------------------------------------- tasks


class TaskListView(ModulePermissionRequiredMixin, View):
    """My tasks / my team's tasks: figure cards that filter, the filter bar and a quick add form."""

    permission_required = "operations.view_task"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List."""
        g = request.GET
        scope = g.get("scope", "mine")
        if scope not in ("mine", "team", "all") or (
            scope == "all" and not request.user.has_perm("operations.change_task")
        ):
            scope = "mine"
        due = g.get("due", "")
        if due not in ("overdue", "today"):
            due = ""
        now = timezone.now()
        qs = services.tasks_for(request.user, scope)
        summary = services.task_summary(request.user, scope, now)
        if not g.get("done"):
            qs = qs.filter(status=TaskStatus.OPEN)
        qs = services.tasks_due(qs, due, now)
        q = (g.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(case__number__icontains=q))
        page = Paginator(qs, PAGE_SIZE).get_page(g.get("page"))
        today = timezone.localdate()
        rows = [(task, _task_bucket(task, now, today)) for task in page.object_list]
        return render(
            request,
            "operations/tasks.html",
            {
                "page_obj": page,
                "paginator": page.paginator,
                "rows": rows,
                "scope": scope,
                "due": due,
                "now": now,
                "summary": summary,
                "overdue_count": summary["overdue"],
                # "Mine" and open tasks are the defaults, so only a change from them is a filter.
                "filtered": bool(q or due or g.get("done") or scope != "mine"),
                "form": TaskForm(initial={"assigned_to": request.user.pk}),
            },
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Add a task without a case."""
        if not request.user.has_perm("operations.add_task"):
            raise Http404
        form = TaskForm(request.POST)
        if form.is_valid():
            services.create_task(form.cleaned_data, request.user)
            messages.success(request, _("Task added."))
        else:
            messages.error(request, _("Give the task a title, due time and person."))
        return redirect("operations:tasks")


def _task_bucket(task: Task, now: dt.datetime, today: dt.date) -> str:
    """The heading a task is listed under: overdue, today, tomorrow, later or done."""
    if task.status == TaskStatus.DONE:
        return "done"
    if task.due_at < now:
        return "overdue"
    day = timezone.localtime(task.due_at).date()
    if day == today:
        return "today"
    if day == today + dt.timedelta(days=1):
        return "tomorrow"
    return "later"


class TaskDoneView(ModulePermissionRequiredMixin, View):
    """Mark a task done (assignee, creator or anyone allowed to change tasks of their team)."""

    permission_required = "operations.change_task"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Complete."""
        from users.services import team_user_ids

        task = get_object_or_404(Task, pk=pk)
        allowed = {task.assigned_to_id, task.created_by_id} | set(team_user_ids(request.user))
        if request.user.pk not in allowed and not request.user.is_superuser:
            raise Http404
        services.complete_task(task, request.user)
        return _safe_next(request, reverse("operations:tasks"))


# --------------------------------------------------------------------------- calendar


class CalendarView(ModulePermissionRequiredMixin, View):
    """Departures, appointments, time limits and deadlines for the next weeks."""

    permission_required = "operations.view_servicecase"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Agenda grouped by day."""
        today = timezone.localdate()
        try:
            start = (
                dt.date.fromisoformat(request.GET.get("start", ""))
                if request.GET.get("start")
                else today
            )
        except ValueError:
            start = today
        days = 14
        end = start + dt.timedelta(days=days - 1)
        entries = services.calendar_entries(request.user, start, end)
        counts = {key: 0 for key in CALENDAR_KINDS}
        for entry in entries:
            counts[_calendar_kind(entry.kind)] += 1
        kind = request.GET.get("kind", "")
        if kind not in CALENDAR_KINDS:
            kind = ""
        shown = [e for e in entries if not kind or _calendar_kind(e.kind) == kind]
        grouped: dict[dt.date, list[Any]] = {}
        for entry in shown:
            grouped.setdefault(entry.day, []).append(entry)
        return render(
            request,
            "operations/calendar.html",
            {
                "days": sorted(grouped.items()),
                "start": start,
                "end": end,
                "today": today,
                "prev": start - dt.timedelta(days=days),
                "next": start + dt.timedelta(days=days),
                "count": len(shown),
                "counts": counts,
                "kind": kind,
                "filtered": bool(kind or request.GET.get("start")),
            },
        )


# Figure cards and the kind filter of the calendar: departures and travel days are one card.
CALENDAR_KINDS = ("travel", "appointment", "limit", "task")


def _calendar_kind(label: str) -> str:
    """The card a calendar entry counts under, from its kind ("Departure", "Time limit", …)."""
    return {"Appointment": "appointment", "Time limit": "limit", "Task": "task"}.get(
        label, "travel"
    )


# --------------------------------------------------------------------------- settings


class ChecklistListView(SettingsListView):
    """Checklist templates."""

    model = ChecklistTemplate
    permission_required = "operations.view_checklisttemplate"
    rows_template = "operations/settings/_checklist_rows.html"
    title = _("Document checklists")
    intro = _(
        "The documents each kind of case needs. A new case copies the best match, so a change "
        "here doesn't touch cases already open."
    )
    create_label = _("Add checklist")
    empty_text = _("No checklists yet. Add one for the visa you process most.")
    empty_icon = "card-checklist"
    search_label = _("Checklist or country")
    columns = [
        (_("Name"), "name"),
        (_("Service"), "get_service_type_display"),
        (_("Countries"), "countries_summary"),
        (_("Visa type"), "visa_type"),
        (_("Active"), "is_active"),
    ]
    create_url_name = "operations:checklist-new"
    create_perm = "operations.add_checklisttemplate"
    edit_url_name = "operations:checklist-edit"
    search_fields = ("name", "countries__name")

    def get_queryset(self) -> Any:
        """With countries and document counts (`distinct` counts, because a country search
        joins the countries too)."""
        return (
            super()
            .get_queryset()
            .prefetch_related("countries")
            .annotate(
                doc_count=Count("items", distinct=True),
                optional_count=Count("items", filter=Q(items__is_mandatory=False), distinct=True),
            )
            # Meta.ordering is dropped from GROUP BY queries, so order again.
            .order_by("service_type", "name")
        )


class _ChecklistForm:
    """Shared wording of the checklist forms."""

    model = ChecklistTemplate
    form_class = ChecklistTemplateForm
    fields_template = "operations/settings/_checklist_fields.html"
    help_template = "operations/settings/_checklist_help.html"
    list_url_name = "operations:checklist-list"


class ChecklistCreateView(_ChecklistForm, SettingsCreateView):
    """New checklist."""

    permission_required = "operations.add_checklisttemplate"
    title = _("New document checklist")
    submit_label = _("Add checklist")


class ChecklistUpdateView(_ChecklistForm, SettingsUpdateView):
    """Edit checklist (cases already open keep their copy)."""

    permission_required = "operations.change_checklisttemplate"
    title = _("Document checklist")


# --------------------------------------------------------------------------- vouchers (Feature Scope 003)


def _voucher_case(request: HttpRequest, pk: Any) -> ServiceCase:
    """A case in scope that has a voucher (others 404)."""
    case = scoped_case(request, pk)
    if not services.has_voucher(case):
        raise Http404
    return case


class CaseVoucherView(ModulePermissionRequiredMixin, View):
    """Printable hotel, tour or Umrah voucher."""

    permission_required = "operations.view_servicecase"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Print."""
        case = _voucher_case(request, pk)
        return render(request, "operations/print/voucher.html", services.voucher_context(case))


class CaseVoucherShareView(ModulePermissionRequiredMixin, View):
    """POST: send the signed voucher link by WhatsApp, SMS or email."""

    permission_required = "operations.view_servicecase"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Send."""
        from sales.forms import SendForm

        case = _voucher_case(request, pk)
        form = SendForm(request.POST)
        form.is_valid()
        sent = services.send_voucher(case, form.channels() or ["WHATSAPP"], request.user)
        if sent:
            messages.success(request, _("Voucher link sent (%(n)s message(s)).") % {"n": len(sent)})
        else:
            messages.error(
                request, _("No message was sent. Check the customer's phone and email first.")
            )
        return redirect("operations:case-detail", pk=case.pk)
