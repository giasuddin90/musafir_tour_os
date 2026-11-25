"""Identifier normalisation for duplicate matching (FR-018, research R12)."""

import phonenumbers

DEFAULT_REGION = "BD"


def normalise_phone(value: str | None) -> str:
    """Return E.164 (`+8801711000000`) for local `01…`, `+880…` and foreign numbers, else ""."""
    text = (value or "").strip()
    if not text:
        return ""
    try:
        number = phonenumbers.parse(text, DEFAULT_REGION)
    except phonenumbers.NumberParseException:
        digits = "".join(ch for ch in text if ch.isdigit() or ch == "+")
        return digits
    if not phonenumbers.is_possible_number(number):
        return "".join(ch for ch in text if ch.isdigit() or ch == "+")
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


def normalise_email(value: str | None) -> str:
    """Lower-case and trim an email."""
    return (value or "").strip().lower()


def normalise_id(value: str | None) -> str:
    """Upper-case passport / NID numbers without spaces or dashes."""
    return "".join((value or "").split()).replace("-", "").upper()
