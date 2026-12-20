"""Per-service-type line details (data-model.md InvoiceLine.details; research R19).

`details` is display-only JSON; PNR and ticket number go to their own indexed columns.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django import forms
from django.utils.formats import date_format
from django.utils.translation import gettext_lazy as _

from core.constants import ServiceType
from core.forms import BootstrapForm, DateInput

DETAIL_FIELDS: dict[str, list[str]] = {
    ServiceType.AIR_TICKET: ["airline", "route", "return_date"],
    ServiceType.VISA: ["country", "visa_type"],
    ServiceType.HOTEL: ["hotel", "city", "check_in", "check_out", "rooms"],
    ServiceType.TOUR: ["package", "start_date", "end_date"],
    ServiceType.HAJJ_UMRAH: ["package", "start_date", "end_date"],
    ServiceType.MEDICAL: ["hospital", "appointment_date"],
    ServiceType.STUDY: ["institution", "programme", "intake"],
    ServiceType.OTHER: [],
}
REQUIRED: dict[str, list[str]] = {
    ServiceType.AIR_TICKET: ["airline", "route"],
    ServiceType.VISA: ["country", "visa_type"],
    ServiceType.HOTEL: ["hotel", "check_in", "check_out"],
    ServiceType.TOUR: ["package"],
    ServiceType.HAJJ_UMRAH: ["package"],
    ServiceType.MEDICAL: ["hospital"],
    ServiceType.STUDY: ["institution"],
}
LABELS = {
    "airline": _("Airline"),
    "route": _("Route"),
    "return_date": _("Return date"),
    "country": _("Country"),
    "visa_type": _("Visa type"),
    "hotel": _("Hotel"),
    "city": _("City"),
    "check_in": _("Check-in"),
    "check_out": _("Check-out"),
    "rooms": _("Rooms"),
    "package": _("Package"),
    "start_date": _("Start date"),
    "end_date": _("End date"),
    "hospital": _("Hospital"),
    "appointment_date": _("Appointment date"),
    "institution": _("Institution"),
    "programme": _("Programme"),
    "intake": _("Intake"),
}
DATE_FIELDS = {"return_date", "check_in", "check_out", "start_date", "end_date", "appointment_date"}
ALL_FIELDS = sorted({f for fields in DETAIL_FIELDS.values() for f in fields})


class LineDetailsForm(BootstrapForm):
    """Every detail field; `clean_for(service_type)` keeps and validates only that type's fields."""

    pnr = forms.CharField(label=_("PNR"), required=False, max_length=20)
    ticket_no = forms.CharField(label=_("Ticket no."), required=False, max_length=30)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        for name in ALL_FIELDS:
            if name in DATE_FIELDS:
                self.fields[name] = forms.DateField(
                    label=LABELS[name],
                    required=False,
                    widget=DateInput(attrs={"class": "form-control"}),
                )
            elif name == "rooms":
                self.fields[name] = forms.IntegerField(
                    label=LABELS[name],
                    required=False,
                    min_value=1,
                    widget=forms.NumberInput(attrs={"class": "form-control"}),
                )
            else:
                self.fields[name] = forms.CharField(
                    label=LABELS[name],
                    required=False,
                    max_length=120,
                    widget=forms.TextInput(attrs={"class": "form-control"}),
                )


def validate_details(
    service_type: str, raw: dict[str, Any]
) -> tuple[dict[str, Any], str, str, dict[str, str]]:
    """Return (details JSON, pnr, ticket_no, errors) for one line of `service_type`."""
    fields = DETAIL_FIELDS.get(service_type, [])
    details: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for name in fields:
        value = raw.get(name)
        if isinstance(value, (dt.date, dt.datetime)):
            value = value.isoformat()
        if value in (None, ""):
            if name in REQUIRED.get(service_type, []):
                errors[name] = _required_message(name)
            continue
        details[name] = value
    if service_type == ServiceType.HOTEL and details.get("check_in") and details.get("check_out"):
        if details["check_out"] <= details["check_in"]:
            errors["check_out"] = str(_("Check-out must be after check-in."))
    pnr = ticket = ""
    if service_type == ServiceType.AIR_TICKET:
        pnr = str(raw.get("pnr") or "").strip().upper()
        ticket = str(raw.get("ticket_no") or "").strip().upper()
    return details, pnr, ticket, errors


def _lowercase(label: Any) -> str:
    """ "Visa type" → "visa type", for a label used inside a sentence."""
    text = str(label)
    return text[:1].lower() + text[1:]


def _required_message(name: str) -> str:
    """What to do about one missing detail, shown beside its box: "Enter the country."."""
    return str(_("Enter the %(field)s.") % {"field": _lowercase(LABELS[name])})


def describe_errors(position: int | None, errors: dict[str, str]) -> str:
    """One sentence for a line's detail errors: "Item 1: enter the country and visa type.".

    Missing details are named together; any other problem (check-out before check-in) follows
    as its own sentence. `position` is the line's index, or None for a single line.
    """
    missing = [
        _lowercase(LABELS[name])
        for name, message in errors.items()
        if message == _required_message(name)
    ]
    others = [message for name, message in errors.items() if message != _required_message(name)]
    sentences = []
    if missing:
        names = (
            missing[0]
            if len(missing) == 1
            else _("%(first)s and %(last)s")
            % {"first": ", ".join(missing[:-1]), "last": missing[-1]}
        )
        sentences.append(str(_("enter the %(names)s.") % {"names": names}))
    sentences.extend(others)
    text = " ".join(sentences)
    if position is None:
        return text[:1].upper() + text[1:]
    return str(_("Item %(n)s: %(text)s") % {"n": position + 1, "text": text})


def detail_rows(line: Any) -> list[tuple[str, str]]:
    """(label, value) rows for print and share layouts."""
    rows: list[tuple[str, str]] = []
    if line.pnr:
        rows.append((str(_("PNR")), line.pnr))
    if line.ticket_no:
        rows.append((str(_("Ticket no.")), line.ticket_no))
    for name in DETAIL_FIELDS.get(line.service_type, []):
        value = (line.details or {}).get(name)
        if value not in (None, ""):
            rows.append((str(LABELS[name]), _display(value)))
    return rows


def _display(value: Any) -> str:
    """Show ISO dates stored in `details` the way the rest of the app shows dates."""
    text = str(value)
    try:
        parsed = dt.date.fromisoformat(text)
    except ValueError:
        return text
    return date_format(parsed, "d M Y")
