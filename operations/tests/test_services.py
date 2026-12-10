"""Story 7 acceptance scenarios: cases from bookings, document gates, tickets, tasks, calendar."""

import datetime as dt

import pytest
from django.utils import timezone

from core.exceptions import DomainError
from operations import services
from operations.models import ServiceCase
from sales.tests.factories import make_invoice, ticket_line, visa_line

pytestmark = pytest.mark.django_db

TZ = dt.timezone(dt.timedelta(hours=6))


def schengen_line():
    return visa_line(
        price="35000",
        description="Schengen tourist visa",
        details_raw={"country": "Germany", "visa_type": "Tourist"},
    )


def held_line(vendor):
    line = ticket_line(vendor)
    line["details_raw"] = {k: v for k, v in line["details_raw"].items() if k != "ticket_no"}
    return line


def _visa_case(customer, seller):
    inv = make_invoice(customer, seller, [schengen_line()])
    return ServiceCase.objects.get(invoice_line__invoice=inv)


# ---------------------------------------------------------------- US7-1: case with checklist


def test_confirmed_schengen_booking_opens_case_with_checklist(now, checklists, customer, seller):
    case = _visa_case(customer, seller)
    assert case.stage == "INQUIRY" and case.is_open
    assert case.checklist.name == "Schengen tourist visa"
    names = list(case.documents.values_list("name", flat=True))
    assert "Bank statement" in names and "Travel insurance" in names
    assert case.number.startswith("CASE-") and case.owner == seller
    assert case.events.filter(text__startswith="Case opened").exists()


def test_other_lines_and_drafts_get_no_case(now, checklists, customer, seller):
    make_invoice(customer, seller, [schengen_line()], confirm=False)
    make_invoice(customer, seller, [{**visa_line(), "service_type": "OTHER"}])
    assert ServiceCase.objects.count() == 0


def test_checklist_matching_prefers_specific(checklists):
    assert (
        services.match_checklist("VISA", "France", "Business visa").name == "Schengen business visa"
    )
    assert services.match_checklist("VISA", "Peru", "Tourist").name == "General visa"
    assert services.match_checklist("VISA", "India", "Medical").name == "Indian medical visa"


# ---------------------------------------------------------------- US7-2: document gates (SC-011)


def test_cannot_pass_documents_while_bank_statement_missing(
    now, checklists, customer, seller, officer
):
    from django.core.files.uploadedfile import SimpleUploadedFile

    case = _visa_case(customer, seller)
    services.advance(case, officer)  # → Checklist
    services.advance(case, officer)  # → Documents
    mandatory = list(case.documents.filter(is_mandatory=True))
    pdf = b"%PDF-1.4\n%%EOF\n"
    for doc in mandatory:
        if doc.name != "Bank statement":
            services.upload_document(
                doc, SimpleUploadedFile("x.pdf", pdf, "application/pdf"), officer
            )
    with pytest.raises(DomainError) as err:
        services.advance(case, officer)
    assert err.value.code == "DOCUMENTS_MISSING" and "Bank statement" in err.value.message
    bank = case.documents.get(name="Bank statement")
    services.upload_document(bank, SimpleUploadedFile("b.pdf", pdf, "application/pdf"), officer)
    services.advance(case, officer)
    assert case.stage == "VERIFICATION"
    with pytest.raises(DomainError):  # not verified against originals yet
        services.advance(case, officer)
    for doc in mandatory:
        services.set_verified(doc, True, officer)
    services.advance(case, officer)
    assert case.stage == "SUBMISSION" and services.documents_locked(case)
    with pytest.raises(DomainError):
        services.set_verified(bank, False, officer)
    services.advance(case, officer)
    assert case.stage == "DECISION"
    with pytest.raises(DomainError):
        services.advance(case, officer)
    services.decide(case, False, officer)
    assert case.outcome == "REJECTED" and case.stage == "DELIVERY"
    services.advance(case, officer)
    assert case.status == "CLOSED"


# ---------------------------------------------------------------- tickets


def test_air_ticket_hold_issue_and_release(now, customer, seller, abc, officer):
    inv = make_invoice(customer, seller, [held_line(abc), held_line(abc)])
    hold, other = ServiceCase.objects.filter(invoice_line__invoice=inv).order_by(
        "created_at", "number"
    )
    assert hold.stage == "HOLD" and services.booking_status(hold) == "HOLD"
    with pytest.raises(DomainError):
        services.issue_ticket(hold, " ", officer)
    services.issue_ticket(hold, "065-2418801175", officer)
    hold.invoice_line.refresh_from_db()
    assert hold.stage == "ISSUED" and hold.invoice_line.ticket_no == "065-2418801175"
    services.release_hold(other, officer)
    assert services.booking_status(other) == "RELEASED" and other.status == "CLOSED"
    with pytest.raises(DomainError):
        services.release_hold(hold, officer)


def test_issued_line_opens_as_issued_and_refund_shows(now, customer, seller, abc, approver):
    from sales.services import request_refund

    inv = make_invoice(customer, seller, [ticket_line(abc)])  # has a ticket number
    case = ServiceCase.objects.get(invoice_line__invoice=inv)
    assert case.stage == "ISSUED"
    request_refund(
        [case.invoice_line],
        {"reason": "Visa refused", "vendor_refund_amount": "60000", "refund_charge": "2000"},
        seller,
    )
    assert services.booking_status(ServiceCase.objects.get(pk=case.pk)) == "REFUND_REQUESTED"


# ---------------------------------------------------------------- US7-4: calendar


def test_calendar_shows_time_limit_with_departures_and_appointments(
    now, checklists, customer, seller, abc, officer
):
    inv = make_invoice(customer, seller, [held_line(abc)])
    ticket = ServiceCase.objects.get(invoice_line__invoice=inv)
    tomorrow_noon = dt.datetime(2026, 11, 25, 12, 0, tzinfo=TZ)
    services.set_booking_details(ticket, "7qx2lm", tomorrow_noon, officer)
    services.add_segment(
        ticket,
        {
            "origin": "dac",
            "destination": "dxb",
            "flight_no": "ek583",
            "departs_at": dt.datetime(2026, 12, 2, 10, 15, tzinfo=TZ),
            "arrives_at": dt.datetime(2026, 12, 2, 13, 40, tzinfo=TZ),
        },
        officer,
    )
    visa = _visa_case(customer, seller)
    services.update_case(
        visa,
        {
            "appointment_at": dt.datetime(2026, 12, 2, 10, 30, tzinfo=TZ),
            "submit_at": "VFS Global, Gulshan",
        },
        officer,
    )
    entries = services.calendar_entries(officer, dt.date(2026, 11, 24), dt.date(2026, 12, 7))
    kinds = [(e.kind, e.day) for e in entries]
    assert ("Time limit", dt.date(2026, 11, 25)) in kinds
    assert ("Departure", dt.date(2026, 12, 2)) in kinds and (
        "Appointment",
        dt.date(2026, 12, 2),
    ) in kinds
    ticket.refresh_from_db()
    assert ticket.travel_date == dt.date(2026, 12, 2) and ticket.invoice_line.pnr == "7QX2LM"
    assert services.alert_time_limits() == 0  # 26 h away: outside the 24 h window
    assert services.alert_time_limits(hours=48) == 1  # the seller (no assignee yet)
    assert services.alert_time_limits(hours=48) == 0  # not repeated while unread


# ---------------------------------------------------------------- US7-3: escalation


def test_overdue_task_escalates_to_manager_once(
    now, checklists, customer, seller, officer, time_machine
):
    from core.models import Notification

    case = _visa_case(customer, seller)
    services.create_task(
        {
            "title": "Collect bank statement",
            "due_at": dt.datetime(2026, 11, 24, 17, 0, tzinfo=TZ),
            "assigned_to": officer,
            "case": case,
        },
        seller,
    )
    assert services.escalate_overdue_tasks() == 0
    time_machine.move_to("2026-11-24 17:30 +06:00", tick=False)
    assert services.escalate_overdue_tasks() == 1
    assert Notification.objects.filter(
        user=seller, kind="TASK_OVERDUE"
    ).exists()  # officer reports to seller
    assert services.escalate_overdue_tasks() == 0


def test_send_update_queues_customer_message(now, checklists, customer, seller, officer):
    from core.seed import seed_templates
    from messaging.models import OutboundMessage

    seed_templates()
    case = _visa_case(customer, seller)
    services.send_update(case, officer)
    message = OutboundMessage.objects.get(object_id=str(case.pk))
    assert case.events.filter(text__startswith="Status update sent").exists()
    assert message.customer == customer


def test_backfill_opens_missing_cases(now, checklists, customer, seller):
    inv = make_invoice(customer, seller, [schengen_line()])
    ServiceCase.objects.filter(invoice_line__invoice=inv).delete()
    assert services.open_missing_cases() == 1
    assert services.open_missing_cases() == 0
    assert timezone.localdate() == dt.date(2026, 11, 24)


# ---------------------------------------------------------------- case list summary strip


def test_case_summary_counts_open_cases_in_scope(now, checklists, customer, seller, officer):
    from operations.constants import CaseStatus, DocStatus

    soon = _visa_case(customer, seller)
    soon.appointment_at = timezone.now() + dt.timedelta(days=3)
    soon.travel_date = timezone.localdate() + dt.timedelta(days=5)
    soon.save()
    ready = _visa_case(customer, seller)
    ready.documents.update(status=DocStatus.VERIFIED)
    ready.appointment_at = timezone.now() - dt.timedelta(days=1)
    ready.travel_date = timezone.localdate() + dt.timedelta(days=30)
    ready.save()
    closed = _visa_case(customer, seller)
    closed.status = CaseStatus.CLOSED
    closed.save()
    assert soon.documents.filter(is_mandatory=True).exists()

    summary = services.case_summary(officer, "VISA")

    assert summary == {"open": 2, "appointments": 1, "travelling": 1, "waiting": 1}
    assert services.case_summary(officer, "TOUR")["open"] == 0
    assert services.case_summary(officer, "")["open"] == 2
