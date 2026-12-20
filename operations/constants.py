"""Operations choices and the stage list of every service line (spec Overview table, Story 7)."""

from typing import Any

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.constants import ServiceType


class CaseStatus(models.TextChoices):
    """Whether work on the case continues."""

    OPEN = "OPEN", _("Open")
    CLOSED = "CLOSED", _("Closed")


class Outcome(models.TextChoices):
    """Embassy (or other authority) decision."""

    APPROVED = "APPROVED", _("Approved")
    REJECTED = "REJECTED", _("Rejected")


class DocStatus(models.TextChoices):
    """One checklist document."""

    MISSING = "MISSING", _("Awaiting customer")
    RECEIVED = "RECEIVED", _("Check original")
    VERIFIED = "VERIFIED", _("Verified")


class TaskStatus(models.TextChoices):
    """Task progress."""

    OPEN = "OPEN", _("Open")
    DONE = "DONE", _("Done")


class BookingStatus(models.TextChoices):
    """Air ticket status shown on the bookings page (derived from the case and the sales line)."""

    HOLD = "HOLD", _("On hold")
    ISSUED = "ISSUED", _("Issued")
    REFUND_REQUESTED = "REFUND_REQUESTED", _("Refund requested")
    REFUNDED = "REFUNDED", _("Refunded")
    RELEASED = "RELEASED", _("Released")
    CANCELLED = "CANCELLED", _("Cancelled")


BOOKING_TONE = {
    BookingStatus.HOLD: "warning",
    BookingStatus.ISSUED: "success",
    BookingStatus.REFUND_REQUESTED: "danger",
    BookingStatus.REFUNDED: "neutral",
    BookingStatus.RELEASED: "neutral",
    BookingStatus.CANCELLED: "neutral",
}

# Filter groups of the bookings page (prototype segmented control).
BOOKING_GROUPS = {
    "hold": {BookingStatus.HOLD},
    "issued": {BookingStatus.ISSUED},
    "changes": {BookingStatus.REFUND_REQUESTED},
    "closed": {BookingStatus.REFUNDED, BookingStatus.RELEASED, BookingStatus.CANCELLED},
}

# Stages after the sale, per service line. A case starts at the first stage (air: Hold or Issued).
STAGES: dict[str, list[tuple[str, str]]] = {
    ServiceType.AIR_TICKET: [("HOLD", "Hold / PNR"), ("ISSUED", "Issued")],
    ServiceType.VISA: [
        ("INQUIRY", "Inquiry"),
        ("CHECKLIST", "Checklist"),
        ("DOCUMENTS", "Documents"),
        ("VERIFICATION", "Verification"),
        ("SUBMISSION", "Submission"),
        ("DECISION", "Decision"),
        ("DELIVERY", "Delivery"),
    ],
    ServiceType.TOUR: [
        ("BOOKING", "Booking"),
        ("PRE_DEPARTURE", "Pre-departure"),
        ("TRIP", "Trip"),
        ("FEEDBACK", "Feedback"),
    ],
    ServiceType.HOTEL: [("CONFIRM", "Confirm"), ("VOUCHER", "Voucher")],
    ServiceType.HAJJ_UMRAH: [
        ("REGISTRATION", "Registration"),
        ("PACKAGE", "Package"),
        ("DOCUMENTS", "Documents"),
        ("VISA", "Visa"),
        ("FLIGHT_HOTEL", "Flight & hotel"),
        ("DEPARTURE", "Departure"),
        ("RETURN", "Return"),
    ],
    ServiceType.MEDICAL: [
        ("HOSPITAL", "Hospital selection"),
        ("APPOINTMENT", "Appointment"),
        ("DOCUMENTS", "Documents"),
        ("MEDICAL_VISA", "Medical visa"),
        ("TRAVEL", "Travel"),
        ("FOLLOW_UP", "Follow-up"),
    ],
    ServiceType.STUDY: [
        ("SHORTLIST", "University shortlist"),
        ("APPLICATION", "Application"),
        ("OFFER", "Offer"),
        ("DOCUMENTS", "Documents"),
        ("STUDENT_VISA", "Student visa"),
        ("DEPARTURE", "Departure"),
    ],
}

# Service lines that get a case (OTHER lines are one-off direct services).
CASE_SERVICE_TYPES = list(STAGES)

RELEASED = "RELEASED"
DOCUMENTS = "DOCUMENTS"
VERIFICATION = "VERIFICATION"
DECISION = "DECISION"

# Short code used in headings, e.g. "VS-03" style labels and the menu.
SERVICE_SHORT = {
    ServiceType.AIR_TICKET: "AIR",
    ServiceType.VISA: "VIS",
    ServiceType.TOUR: "TUR",
    ServiceType.HOTEL: "HTL",
    ServiceType.HAJJ_UMRAH: "UMR",
    ServiceType.MEDICAL: "MED",
    ServiceType.STUDY: "STU",
}


# Services that get a customer voucher, with the voucher's printed title.
VOUCHER_TITLES: dict[str, Any] = {
    ServiceType.HOTEL: _("Hotel voucher"),
    ServiceType.TOUR: _("Tour voucher"),
    ServiceType.HAJJ_UMRAH: _("Umrah voucher"),
}

# Bootstrap icon of each service, for the case rows and the case page's card heads.
SERVICE_ICONS: dict[str, str] = {
    ServiceType.AIR_TICKET: "airplane",
    ServiceType.VISA: "passport",
    ServiceType.TOUR: "suitcase2",
    ServiceType.HOTEL: "building",
    ServiceType.HAJJ_UMRAH: "moon-stars",
    ServiceType.MEDICAL: "heart-pulse",
    ServiceType.STUDY: "mortarboard",
}
