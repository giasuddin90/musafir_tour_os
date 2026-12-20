"""Operations services (Story 7): cases from confirmed bookings, stage gates, checklists, tickets,
tasks with escalation and the travel calendar. Business rules live here and raise `DomainError`."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy

from core.constants import DocType, NotificationKind, ServiceType
from core.exceptions import DomainError
from operations.constants import (
    CASE_SERVICE_TYPES,
    DECISION,
    DOCUMENTS,
    RELEASED,
    STAGES,
    VERIFICATION,
    BookingStatus,
    CaseStatus,
    DocStatus,
    Outcome,
    TaskStatus,
)
from operations.models import (
    CaseDocument,
    CaseEvent,
    ChecklistTemplate,
    FlightSegment,
    ServiceCase,
    Task,
)

ZERO = Decimal("0.00")


def log(case: ServiceCase, text: str, by: Any = None) -> CaseEvent:
    """Add an activity entry."""
    return CaseEvent.objects.create(case=case, text=text[:255], by=by)


# --------------------------------------------------------------------------- opening cases


def match_checklist(service_type: str, country: str = "", visa_type: str = "") -> Any:
    """Most specific active template: country + visa type beats country beats generic.

    The case's country is free text from the invoice line, so it is looked up by country name
    or ISO code; a template linked to countries applies only to those countries.
    """
    from core.models import Country

    match = Country.objects.match(country)
    visa_l = visa_type.strip().lower()
    best, best_score = None, -1
    templates = ChecklistTemplate.objects.filter(
        service_type=service_type, is_active=True
    ).prefetch_related("countries")
    for template in templates:
        countries = {c.pk for c in template.countries.all()}
        if countries and (match is None or match.pk not in countries):
            continue
        if template.visa_type and template.visa_type.strip().lower() not in visa_l:
            continue
        score = (2 if countries else 0) + (1 if template.visa_type else 0)
        if score > best_score:
            best, best_score = template, score
    return best


def attach_checklist(case: ServiceCase, template: ChecklistTemplate, by: Any = None) -> int:
    """Copy the template's items onto the case (existing documents are kept)."""
    existing = set(case.documents.values_list("name", flat=True))
    added = 0
    for item in template.items.all():
        if item.name in existing:
            continue
        CaseDocument.objects.create(
            case=case,
            position=item.position,
            name=item.name,
            rule=item.rule,
            is_mandatory=item.is_mandatory,
        )
        added += 1
    case.checklist = template
    case.save(update_fields=["checklist", "updated_at"])
    if added:
        log(case, f"{template.name} checklist attached ({added} documents)", by)
    return added


def open_case(line: Any, by_user: Any = None) -> ServiceCase | None:
    """Create the case of a confirmed invoice line (idempotent; OTHER lines get none)."""
    from core.services import next_document_number

    if line.service_type not in CASE_SERVICE_TYPES:
        return None
    existing = ServiceCase.objects.filter(invoice_line=line).first()
    if existing is not None:
        return existing
    invoice = line.invoice
    stages = STAGES[line.service_type]
    stage = stages[0][0]
    if line.service_type == ServiceType.AIR_TICKET and line.ticket_no:
        stage = "ISSUED"
    details = line.details or {}
    travel_date = line.travel_date
    if travel_date is None:
        for key in ("start_date", "check_in", "appointment_date"):
            if details.get(key):
                try:
                    travel_date = dt.date.fromisoformat(str(details[key])[:10])
                except ValueError:
                    pass
                break
    case = ServiceCase.objects.create(
        number=next_document_number(DocType.SERVICE_CASE, timezone.localdate()),
        invoice_line=line,
        service_type=line.service_type,
        customer=invoice.customer,
        traveller=line.travellers.first(),
        owner=invoice.owner,
        title=line.description,
        stage=stage,
        travel_date=travel_date,
        country=str(details.get("country", ""))[:60],
        visa_type=str(details.get("visa_type", ""))[:60],
    )
    log(case, f"Case opened from invoice {invoice.number}", by_user)
    template = match_checklist(line.service_type, case.country, case.visa_type)
    if template is not None:
        attach_checklist(case, template, by_user)
    return case


def open_cases_for_invoice(invoice: Any, by_user: Any = None) -> list[ServiceCase]:
    """Every confirmed booking creates its cases (called from `sales.confirm_invoice`)."""
    cases = []
    for line in invoice.lines.all():
        case = open_case(line, by_user)
        if case is not None:
            cases.append(case)
    return cases


def open_missing_cases() -> int:
    """Back-fill cases for confirmed invoices created before operations existed."""
    from sales.constants import InvoiceState
    from sales.models import InvoiceLine

    lines = InvoiceLine.objects.filter(
        invoice__state=InvoiceState.CONFIRMED,
        service_type__in=CASE_SERVICE_TYPES,
        service_case__isnull=True,
        invoice__deleted_at__isnull=True,
    ).select_related("invoice")
    return sum(1 for line in lines if open_case(line) is not None)


# --------------------------------------------------------------------------- stages and documents


def stage_index(case: ServiceCase, stage: str | None = None) -> int:
    """Position of a stage in the case's flow (-1 when unknown)."""
    codes = [code for code, _label in case.stages]
    stage = stage or case.stage
    return codes.index(stage) if stage in codes else -1


def missing_documents(case: ServiceCase, need: str) -> list[CaseDocument]:
    """Mandatory documents not yet at `need` (RECEIVED accepts verified ones too)."""
    ok = (
        {DocStatus.VERIFIED}
        if need == DocStatus.VERIFIED
        else {DocStatus.RECEIVED, DocStatus.VERIFIED}
    )
    return [d for d in case.documents.filter(is_mandatory=True) if d.status not in ok]


def _gate(case: ServiceCase) -> None:
    """Refuse to leave Documents / Verification while mandatory documents are missing (SC-011)."""
    need = None
    if case.stage == DOCUMENTS:
        need = DocStatus.RECEIVED
        if VERIFICATION not in dict(case.stages):
            need = DocStatus.VERIFIED  # flows without a verification stage check here
    elif case.stage == VERIFICATION:
        need = DocStatus.VERIFIED
    if need is None:
        return
    missing = missing_documents(case, need)
    if missing:
        verb = "verified" if need == DocStatus.VERIFIED else "received"
        names = ", ".join(d.name for d in missing)
        raise DomainError(
            "DOCUMENTS_MISSING", f"These mandatory documents are not {verb} yet: {names}."
        )


def documents_locked(case: ServiceCase) -> bool:
    """Checklist ticks freeze once the case has passed its document stages."""
    codes = dict(case.stages)
    last = VERIFICATION if VERIFICATION in codes else DOCUMENTS
    if last not in codes:
        return not case.is_open
    return not case.is_open or stage_index(case) > stage_index(case, last)


def advance(case: ServiceCase, by_user: Any) -> ServiceCase:
    """Move to the next stage; the last stage closes the case. Decisions use `decide()`."""
    if not case.is_open:
        raise DomainError("CASE_CLOSED", "This case is closed.")
    if case.service_type == ServiceType.AIR_TICKET:
        raise DomainError("USE_TICKET_ACTIONS", "Issue or release the ticket instead.")
    if case.stage == DECISION and not case.outcome:
        raise DomainError("DECISION_NEEDED", "Record the decision first.")
    _gate(case)
    index = stage_index(case)
    codes = [code for code, _label in case.stages]
    if index >= len(codes) - 1:
        return close_case(case, by_user)
    case.stage = codes[index + 1]
    case.save(update_fields=["stage", "updated_at"])
    log(case, f"Moved to {case.stage_label}", by_user)
    return case


def decide(case: ServiceCase, approved: bool, by_user: Any) -> ServiceCase:
    """Record the embassy decision and move on to delivery."""
    if case.stage != DECISION or not case.is_open:
        raise DomainError("NOT_AT_DECISION", "The case is not waiting for a decision.")
    case.outcome = Outcome.APPROVED if approved else Outcome.REJECTED
    case.decided_at = timezone.now()
    codes = [code for code, _label in case.stages]
    case.stage = codes[stage_index(case) + 1]
    case.save(update_fields=["outcome", "decided_at", "stage", "updated_at"])
    log(case, f"Decision: {'approved' if approved else 'refused'}", by_user)
    return case


def close_case(case: ServiceCase, by_user: Any) -> ServiceCase:
    """Finish the case."""
    case.status = CaseStatus.CLOSED
    case.closed_at = timezone.now()
    case.save(update_fields=["status", "closed_at", "updated_at"])
    log(case, "Case closed", by_user)
    return case


def reopen_case(case: ServiceCase, by_user: Any) -> ServiceCase:
    """Undo a close (not for released tickets)."""
    if case.is_open or case.stage == RELEASED:
        raise DomainError("CANNOT_REOPEN", "This case cannot be reopened.")
    case.status = CaseStatus.OPEN
    case.closed_at = None
    case.save(update_fields=["status", "closed_at", "updated_at"])
    log(case, "Case reopened", by_user)
    return case


def upload_document(document: CaseDocument, upload: Any, by_user: Any) -> CaseDocument:
    """Attach the customer's copy; the document now waits for checking against the original."""
    if documents_locked(document.case):
        raise DomainError("CHECKLIST_LOCKED", "The checklist is locked at this stage.")
    document.file = upload
    document.original_name = getattr(upload, "name", "")[:255]
    if document.status == DocStatus.MISSING:
        document.status = DocStatus.RECEIVED
    document.save()
    log(document.case, f"{document.name} uploaded", by_user)
    return document


def set_verified(document: CaseDocument, verified: bool, by_user: Any) -> CaseDocument:
    """Tick (or untick) a document once the original has been checked."""
    if documents_locked(document.case):
        raise DomainError("CHECKLIST_LOCKED", "The checklist is locked at this stage.")
    if verified:
        document.status = DocStatus.VERIFIED
        document.verified_by = by_user
        document.verified_at = timezone.now()
    else:
        document.status = DocStatus.RECEIVED if document.file else DocStatus.MISSING
        document.verified_by = None
        document.verified_at = None
    document.save()
    log(document.case, f"{document.name} {'verified' if verified else 'un-ticked'}", by_user)
    return document


def add_document(
    case: ServiceCase, name: str, rule: str, mandatory: bool, by_user: Any
) -> CaseDocument:
    """Ad-hoc checklist line (embassy asked for something extra)."""
    if documents_locked(case):
        raise DomainError("CHECKLIST_LOCKED", "The checklist is locked at this stage.")
    position = (
        case.documents.order_by("-position").values_list("position", flat=True).first() or 0
    ) + 1
    document = CaseDocument.objects.create(
        case=case,
        name=name.strip()[:120],
        rule=rule.strip()[:255],
        is_mandatory=mandatory,
        position=position,
    )
    log(case, f"Checklist item added: {document.name}", by_user)
    return document


def update_case(case: ServiceCase, data: dict[str, Any], by_user: Any) -> ServiceCase:
    """Appointment, submission place, reference, assignee and travel date."""
    fields = ["submit_at", "appointment_at", "reference", "assigned_to", "travel_date"]
    changed = []
    for name in fields:
        if name in data and getattr(case, name) != data[name]:
            setattr(case, name, data[name])
            changed.append(name)
    if not changed:
        return case
    case.save(update_fields=[*changed, "updated_at"])
    if "assigned_to" in changed and case.assigned_to and case.assigned_to != by_user:
        from core.services import notify

        notify(
            case.assigned_to,
            NotificationKind.TASK_ASSIGNED,
            f"Case {case.number} ({case.title}) was assigned to you.",
            f"/cases/{case.pk}/",
        )
    if "appointment_at" in changed and case.appointment_at:
        log(
            case,
            f"Appointment set for {timezone.localtime(case.appointment_at):%d %b, %H:%M}",
            by_user,
        )
    else:
        log(case, "Case details updated", by_user)
    return case


def send_update(case: ServiceCase, by_user: Any) -> Any:
    """Tell the customer the current stage (WhatsApp first, SMS fallback)."""
    from company.models import CompanyProfile
    from messaging.constants import Purpose
    from messaging.services import send_to_customer

    outbound = send_to_customer(
        case.customer,
        "CASE_UPDATE",
        {
            "customer_name": case.customer.name,
            "service": case.title,
            "stage": case.stage_label if not case.outcome else case.get_outcome_display(),
            "number": case.number,
            "staff_name": getattr(by_user, "full_name", ""),
            "company": CompanyProfile.load().name,
        },
        context_object=case,
        purpose=Purpose.TRANSACTIONAL,
    )
    log(case, f"Status update sent to customer ({outbound.get_channel_display()})", by_user)
    return outbound


# --------------------------------------------------------------------------- air tickets (OP-02)


def booking_status(case: ServiceCase) -> str:
    """Ticket status from the case stage and the sales line's refunds."""
    from sales.constants import InvoiceState, RefundStatus

    if case.stage == RELEASED:
        return BookingStatus.RELEASED
    line = case.invoice_line
    refunds = [r.status for r in line.refunds.all()]
    if RefundStatus.APPROVED in refunds:
        return BookingStatus.REFUNDED
    if RefundStatus.REQUESTED in refunds:
        return BookingStatus.REFUND_REQUESTED
    if line.invoice.state == InvoiceState.CANCELLED:
        return BookingStatus.CANCELLED
    return BookingStatus.HOLD if case.stage == "HOLD" else BookingStatus.ISSUED


def bookings_queryset(user: Any, service: str = "AIR_TICKET", q: str = "") -> Any:
    """Bookings visible to the user, with everything the page shows."""
    from sales.models import LineRefund

    qs = (
        ServiceCase.objects.visible_to(user)
        .select_related(
            "customer", "owner", "invoice_line__invoice", "invoice_line__vendor", "traveller"
        )
        .prefetch_related(
            "segments",
            Prefetch("invoice_line__refunds", queryset=LineRefund.objects.order_by("-created_at")),
            "invoice_line__reissues",
            "invoice_line__travellers",
        )
    )
    if service:
        qs = qs.filter(service_type=service)
    else:
        qs = qs.filter(
            service_type__in=[
                ServiceType.AIR_TICKET,
                ServiceType.TOUR,
                ServiceType.HOTEL,
                ServiceType.HAJJ_UMRAH,
            ]
        )
    q = q.strip()
    if q:
        qs = qs.filter(
            Q(invoice_line__pnr__icontains=q)
            | Q(invoice_line__ticket_no__icontains=q)
            | Q(customer__name__icontains=q)
            | Q(traveller__full_name__icontains=q)
            | Q(invoice_line__travellers__full_name__icontains=q)
            | Q(number__icontains=q)
        ).distinct()
    return qs.order_by("time_limit", "travel_date", "-created_at")


def set_booking_details(case: ServiceCase, pnr: str, time_limit: Any, by_user: Any) -> ServiceCase:
    """PNR and ticketing time limit of a held ticket."""
    if case.service_type != ServiceType.AIR_TICKET:
        raise DomainError("NOT_A_TICKET", "Only air tickets have a PNR and time limit.")
    line = case.invoice_line
    pnr = (pnr or "").strip().upper()[:20]
    if pnr != line.pnr:
        line.pnr = pnr
        line.save(update_fields=["pnr", "updated_at"])
    if case.time_limit != time_limit:
        case.time_limit = time_limit
        case.save(update_fields=["time_limit", "updated_at"])
    log(case, "Booking details updated", by_user)
    return case


def issue_ticket(case: ServiceCase, ticket_no: str, by_user: Any) -> ServiceCase:
    """Hold → Issued with the e-ticket number."""
    if case.service_type != ServiceType.AIR_TICKET or case.stage != "HOLD" or not case.is_open:
        raise DomainError("NOT_ON_HOLD", "Only a ticket on hold can be issued.")
    ticket_no = (ticket_no or "").strip().upper()[:30]
    if not ticket_no:
        raise DomainError("TICKET_NO_REQUIRED", "Enter the e-ticket number.")
    with transaction.atomic():
        line = case.invoice_line
        line.ticket_no = ticket_no
        line.save(update_fields=["ticket_no", "updated_at"])
        case.stage = "ISSUED"
        case.time_limit = None
        case.save(update_fields=["stage", "time_limit", "updated_at"])
        log(case, f"Ticket issued: {ticket_no}", by_user)
    return case


def release_hold(case: ServiceCase, by_user: Any) -> ServiceCase:
    """Give the seats back to the airline; the case closes."""
    if case.service_type != ServiceType.AIR_TICKET or case.stage != "HOLD" or not case.is_open:
        raise DomainError("NOT_ON_HOLD", "Only a ticket on hold can be released.")
    case.stage = RELEASED
    case.status = CaseStatus.CLOSED
    case.closed_at = timezone.now()
    case.time_limit = None
    case.save(update_fields=["stage", "status", "closed_at", "time_limit", "updated_at"])
    log(case, "Hold released, seats returned to the airline", by_user)
    return case


def add_segment(case: ServiceCase, data: dict[str, Any], by_user: Any) -> FlightSegment:
    """Add a flight to the itinerary (first departure becomes the travel date)."""
    if case.service_type != ServiceType.AIR_TICKET:
        raise DomainError("NOT_A_TICKET", "Only air tickets have flights.")
    arrives = data.get("arrives_at")
    if arrives and arrives <= data["departs_at"]:
        raise DomainError("ARRIVAL_BEFORE_DEPARTURE", "Arrival must be after departure.")
    segment = FlightSegment.objects.create(
        case=case,
        position=case.segments.count(),
        origin=data["origin"].strip().upper()[:3],
        destination=data["destination"].strip().upper()[:3],
        flight_no=data["flight_no"].strip().upper()[:12],
        departs_at=data["departs_at"],
        arrives_at=arrives,
    )
    first = case.segments.order_by("departs_at").first()
    if first is not None:
        day = timezone.localtime(first.departs_at).date()
        if case.travel_date != day:
            case.travel_date = day
            case.save(update_fields=["travel_date", "updated_at"])
    log(case, f"Flight added: {segment}", by_user)
    return segment


def alert_time_limits(now: dt.datetime | None = None, hours: int = 24) -> int:
    """Warn the seller (and assignee) about holds whose time limit falls within `hours`."""
    from core.services import notify

    now = now or timezone.now()
    sent = 0
    for case in ServiceCase.objects.filter(
        service_type=ServiceType.AIR_TICKET,
        stage="HOLD",
        status=CaseStatus.OPEN,
        time_limit__isnull=False,
        time_limit__lte=now + dt.timedelta(hours=hours),
    ).select_related("owner", "assigned_to", "invoice_line"):
        text = (
            f"Ticket {case.invoice_line.pnr or case.number} must be issued by "
            f"{timezone.localtime(case.time_limit):%d %b %H:%M}."
        )
        for user in {case.owner, case.assigned_to} - {None}:
            if notify(
                user,
                NotificationKind.TICKET_TIME_LIMIT,
                text,
                f"/bookings/?selected={case.pk}",
                f"tl:{case.pk}",
            ):
                sent += 1
    return sent


# --------------------------------------------------------------------------- tasks


def create_task(data: dict[str, Any], by_user: Any) -> Task:
    """Assign a task with a deadline; the assignee is notified."""
    from core.services import notify

    if not data.get("title", "").strip():
        raise DomainError("TITLE_REQUIRED", "Describe the task.")
    task = Task.objects.create(
        case=data.get("case"),
        title=data["title"].strip()[:200],
        due_at=data["due_at"],
        assigned_to=data["assigned_to"],
        created_by=by_user,
    )
    if task.case:
        log(task.case, f"Task for {task.assigned_to}: {task.title}", by_user)
    if task.assigned_to != by_user:
        notify(
            task.assigned_to,
            NotificationKind.TASK_ASSIGNED,
            f"New task: {task.title} (due {timezone.localtime(task.due_at):%d %b %H:%M})",
            "/tasks/",
        )
    return task


def complete_task(task: Task, by_user: Any) -> Task:
    """Mark done."""
    if task.status == TaskStatus.DONE:
        return task
    task.status = TaskStatus.DONE
    task.done_at = timezone.now()
    task.save(update_fields=["status", "done_at", "updated_at"])
    if task.case:
        log(task.case, f"Task done: {task.title}", by_user)
    return task


def escalate_overdue_tasks(now: dt.datetime | None = None) -> int:
    """Tasks past their deadline and not done go to the assignee's manager (once)."""
    from core.services import notify

    now = now or timezone.now()
    count = 0
    for task in Task.objects.filter(
        status=TaskStatus.OPEN, due_at__lt=now, escalated_at__isnull=True
    ).select_related("assigned_to__staff_profile__reports_to", "case"):
        profile = getattr(task.assigned_to, "staff_profile", None)
        manager = profile.reports_to if profile else None
        url = f"/cases/{task.case_id}/" if task.case_id else "/tasks/?scope=team"
        notify(task.assigned_to, NotificationKind.TASK_OVERDUE, f"Overdue: {task.title}", url)
        if manager is not None:
            notify(
                manager,
                NotificationKind.TASK_OVERDUE,
                f"{task.assigned_to}'s task is overdue: {task.title}",
                url,
            )
        task.escalated_at = now
        task.save(update_fields=["escalated_at", "updated_at"])
        if task.case:
            log(task.case, f"Task overdue, escalated: {task.title}")
        count += 1
    return count


def case_summary(user: Any, service: str = "") -> dict[str, int]:
    """Figures for the case list strip, calculated (never stored) over the open cases in scope.

    `appointments` and `travelling` look 7 days ahead; `waiting` counts cases with a mandatory
    document that is not verified yet.
    """
    now = timezone.now()
    today = timezone.localdate()
    week = dt.timedelta(days=7)
    qs = ServiceCase.objects.visible_to(user).open()
    if service:
        qs = qs.filter(service_type=service)
    unverified = CaseDocument.objects.filter(case=OuterRef("pk"), is_mandatory=True).exclude(
        status=DocStatus.VERIFIED
    )
    return qs.aggregate(
        open=Count("pk", distinct=True),
        appointments=Count(
            "pk",
            filter=Q(appointment_at__gte=now, appointment_at__lt=now + week),
            distinct=True,
        ),
        travelling=Count(
            "pk", filter=Q(travel_date__gte=today, travel_date__lte=today + week), distinct=True
        ),
        waiting=Count("pk", filter=Q(Exists(unverified)), distinct=True),
    )


CASE_WHEN = ("waiting", "appointments", "travelling")


def cases_when(qs: Any, when: str) -> Any:
    """Narrow cases to one figure card of `case_summary`, with the same rule as its count.

    `waiting`: a mandatory document not verified; `appointments` / `travelling`: in the next 7
    days. Any other value leaves the queryset as it is.
    """
    now = timezone.now()
    today = timezone.localdate()
    week = dt.timedelta(days=7)
    if when == "waiting":
        unverified = CaseDocument.objects.filter(case=OuterRef("pk"), is_mandatory=True).exclude(
            status=DocStatus.VERIFIED
        )
        return qs.filter(Exists(unverified))
    if when == "appointments":
        return qs.filter(appointment_at__gte=now, appointment_at__lt=now + week)
    if when == "travelling":
        return qs.filter(travel_date__gte=today, travel_date__lte=today + week)
    return qs


def task_summary(user: Any, scope: str, now: dt.datetime) -> dict[str, int]:
    """Figures for the task list cards over the tasks in `scope`, calculated (never stored).

    `due_today` leaves out what is already overdue, as the list's "Today" group does; `done_week`
    counts tasks finished in the last 7 days.
    """
    today = timezone.localdate()
    tz = timezone.get_current_timezone()
    day_end = dt.datetime.combine(today, dt.time.max, tzinfo=tz)
    qs = tasks_for(user, scope).order_by()
    return qs.aggregate(
        open=Count("pk", filter=Q(status=TaskStatus.OPEN)),
        overdue=Count("pk", filter=Q(status=TaskStatus.OPEN, due_at__lt=now)),
        due_today=Count(
            "pk", filter=Q(status=TaskStatus.OPEN, due_at__gte=now, due_at__lte=day_end)
        ),
        done_week=Count(
            "pk", filter=Q(status=TaskStatus.DONE, done_at__gte=now - dt.timedelta(days=7))
        ),
    )


def tasks_due(qs: Any, due: str, now: dt.datetime) -> Any:
    """Open tasks that are overdue (`overdue`) or due later today (`today`); else unchanged."""
    if due == "overdue":
        return qs.filter(status=TaskStatus.OPEN, due_at__lt=now)
    if due == "today":
        tz = timezone.get_current_timezone()
        day_end = dt.datetime.combine(timezone.localdate(), dt.time.max, tzinfo=tz)
        return qs.filter(status=TaskStatus.OPEN, due_at__gte=now, due_at__lte=day_end)
    return qs


def tasks_for(user: Any, scope: str = "mine") -> Any:
    """Open tasks first: mine, my team's, or all (with the case permission at company level)."""
    from users.services import team_user_ids

    qs = Task.objects.select_related("case", "assigned_to")
    if scope == "team":
        qs = qs.filter(assigned_to_id__in=list(team_user_ids(user)))
    elif scope != "all":
        qs = qs.filter(assigned_to=user)
    # "OPEN" sorts after "DONE", so a descending status puts open tasks first.
    return qs.order_by("-status", "due_at")


# --------------------------------------------------------------------------- calendar


@dataclass
class CalendarEntry:
    """One line of the travel calendar."""

    at: dt.datetime | dt.date
    day: dt.date
    kind: str
    tone: str
    title: str
    detail: str
    url: str

    @property
    def has_time(self) -> bool:
        """Departures, appointments and deadlines have a time; travel days do not."""
        return isinstance(self.at, dt.datetime)


def _day(value: Any) -> dt.date:
    return timezone.localtime(value).date() if isinstance(value, dt.datetime) else value


def calendar_entries(user: Any, start: dt.date, end: dt.date) -> list[CalendarEntry]:
    """Departures, visa appointments, ticket time limits and task deadlines in [start, end]."""
    tz = timezone.get_current_timezone()
    lo = dt.datetime.combine(start, dt.time.min, tzinfo=tz)
    hi = dt.datetime.combine(end, dt.time.max, tzinfo=tz)
    cases = ServiceCase.objects.visible_to(user).select_related("customer", "invoice_line")
    entries: list[CalendarEntry] = []
    for seg in FlightSegment.objects.filter(
        case__in=cases.filter(status=CaseStatus.OPEN), departs_at__range=(lo, hi)
    ).select_related("case__customer", "case__invoice_line"):
        entries.append(
            CalendarEntry(
                seg.departs_at,
                _day(seg.departs_at),
                "Departure",
                "info",
                f"{seg.origin} → {seg.destination} {seg.flight_no}",
                f"{seg.case.customer} · PNR {seg.case.invoice_line.pnr or '—'}",
                f"/bookings/?selected={seg.case_id}",
            )
        )
    for case in (
        cases.open()
        .exclude(service_type=ServiceType.AIR_TICKET)
        .filter(travel_date__range=(start, end))
    ):
        entries.append(
            CalendarEntry(
                case.travel_date,
                case.travel_date,
                "Travel",
                "info",
                case.title,
                str(case.customer),
                f"/cases/{case.pk}/",
            )
        )
    for case in cases.open().filter(appointment_at__range=(lo, hi)):
        entries.append(
            CalendarEntry(
                case.appointment_at,
                _day(case.appointment_at),
                "Appointment",
                "warning",
                f"{case.title} · {case.submit_at or 'appointment'}",
                str(case.customer),
                f"/cases/{case.pk}/",
            )
        )
    for case in cases.open().filter(stage="HOLD", time_limit__range=(lo, hi)):
        entries.append(
            CalendarEntry(
                case.time_limit,
                _day(case.time_limit),
                "Time limit",
                "danger",
                f"Issue PNR {case.invoice_line.pnr or case.number}",
                str(case.customer),
                f"/bookings/?selected={case.pk}",
            )
        )
    for task in tasks_for(user, "team").filter(status=TaskStatus.OPEN, due_at__range=(lo, hi)):
        entries.append(
            CalendarEntry(
                task.due_at,
                _day(task.due_at),
                "Task",
                "neutral",
                task.title,
                str(task.assigned_to),
                f"/cases/{task.case_id}/" if task.case_id else "/tasks/",
            )
        )

    def sort_key(e: CalendarEntry) -> tuple[dt.date, dt.time]:
        t = timezone.localtime(e.at).time() if isinstance(e.at, dt.datetime) else dt.time.min
        return e.day, t

    return sorted(entries, key=sort_key)


# --------------------------------------------------------------------------- home cards


def dashboard_counts(user: Any, today: dt.date) -> list[dict[str, Any]]:
    """Tickets on hold and open visa cases."""
    cases = ServiceCase.objects.visible_to(user).open()
    return [
        {
            "key": "tickets_on_hold",
            "label": gettext_lazy("Tickets on hold"),
            "value": cases.filter(service_type=ServiceType.AIR_TICKET, stage="HOLD").count(),
            "url": f"{reverse('operations:bookings')}?filter=hold",
        },
        {
            "key": "open_visa_cases",
            "label": gettext_lazy("Open visa cases"),
            "value": cases.filter(service_type=ServiceType.VISA).count(),
            "url": reverse("operations:case-list"),
        },
    ]


# --------------------------------------------------------------------------- vouchers (Feature Scope 003)

VOUCHER_KIND = "v"


def has_voucher(case: ServiceCase) -> bool:
    """Hotel, tour and Umrah cases of a confirmed booking whose line has no approved refund."""
    from sales.constants import InvoiceState, RefundStatus

    from operations.constants import VOUCHER_TITLES

    line = case.invoice_line
    return (
        case.service_type in VOUCHER_TITLES
        and line.invoice.state == InvoiceState.CONFIRMED
        and not line.refunds.filter(status=RefundStatus.APPROVED).exists()
    )


def voucher_token(case: ServiceCase) -> str:
    """Signed token for the customer's voucher page `/s/v/<token>/`."""
    from core import sharing

    return sharing.sign(VOUCHER_KIND, case.pk)


def voucher_link(case: ServiceCase) -> str:
    """Absolute signed link to the voucher page."""
    from core import sharing

    return sharing.url(VOUCHER_KIND, case.pk)


def resolve_voucher_token(token: str) -> ServiceCase | None:
    """The case of a valid, unexpired voucher token that still has a voucher, else None."""
    from core import sharing

    pk = sharing.unsign(VOUCHER_KIND, token)
    if pk is None:
        return None
    case = (
        ServiceCase.objects.select_related("customer", "invoice_line__invoice")
        .filter(pk=pk)
        .first()
    )
    return case if case is not None and has_voucher(case) else None


def _date(value: Any) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def voucher_context(case: ServiceCase) -> dict[str, Any]:
    """What the voucher shows: names, the stay or package, dates and the confirmation reference.

    No prices, vendor or identity data: the voucher is handed to the hotel or guide.
    """
    from operations.constants import VOUCHER_TITLES

    line = case.invoice_line
    details = line.details or {}
    is_hotel = case.service_type == ServiceType.HOTEL
    start = _date(details.get("check_in" if is_hotel else "start_date")) or case.travel_date
    end = _date(details.get("check_out" if is_hotel else "end_date"))
    nights = (end - start).days if start and end and end > start else None
    return {
        "case": case,
        "title": VOUCHER_TITLES[case.service_type],
        "is_hotel": is_hotel,
        "place": details.get("hotel" if is_hotel else "package", "") or line.description,
        "city": details.get("city", ""),
        "rooms": details.get("rooms", ""),
        "start": start,
        "end": end,
        "nights": nights,
        "travellers": [t.full_name for t in line.travellers.all()],
    }


def send_voucher(case: ServiceCase, channels: list[str], by_user: Any) -> list[Any]:
    """Send the voucher link by WhatsApp, SMS or email and note it on the case."""
    from messaging.services import share_document

    if not has_voucher(case):
        raise DomainError("NO_VOUCHER", "This booking has no voucher.")
    sent = share_document(case.customer, case, channels, by_user)
    if sent:
        log(case, f"{voucher_context(case)['title']} sent ({len(sent)} message(s))", by_user)
    return sent
