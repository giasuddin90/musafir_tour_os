"""Message template keys, channels and the placeholders each key may use."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class TemplateKey(models.TextChoices):
    """Template purposes (no payment-due, overdue or travel-date reminders — out of scope)."""

    INVOICE = "INVOICE", _("Invoice")
    RECEIPT = "RECEIPT", _("Receipt")
    REFUND_NOTE = "REFUND_NOTE", _("Refund note")
    REISSUE_NOTICE = "REISSUE_NOTICE", _("Reissue notice")
    DOCUMENT_READY = "DOCUMENT_READY", _("Document ready")
    PASSPORT_EXPIRY = "PASSPORT_EXPIRY", _("Passport expiry")
    BIRTHDAY = "BIRTHDAY", _("Birthday greeting")
    ANNIVERSARY = "ANNIVERSARY", _("Anniversary greeting")
    FOLLOW_UP = "FOLLOW_UP", _("Follow-up")
    CASE_UPDATE = "CASE_UPDATE", _("Service case update")


class TemplateChannel(models.TextChoices):
    """Channels a template can be sent on."""

    WHATSAPP = "WHATSAPP", _("WhatsApp")
    SMS = "SMS", _("SMS")
    EMAIL = "EMAIL", _("Email")


ALLOWED_PLACEHOLDERS: dict[str, frozenset[str]] = {
    TemplateKey.INVOICE: frozenset(
        {"customer_name", "number", "total", "balance", "link", "company"}
    ),
    TemplateKey.RECEIPT: frozenset({"customer_name", "number", "amount", "link", "company"}),
    TemplateKey.REFUND_NOTE: frozenset({"customer_name", "number", "amount", "link", "company"}),
    TemplateKey.REISSUE_NOTICE: frozenset({"customer_name", "number", "charge", "link", "company"}),
    TemplateKey.DOCUMENT_READY: frozenset({"customer_name", "document", "link", "company"}),
    TemplateKey.PASSPORT_EXPIRY: frozenset(
        {"customer_name", "traveller", "expiry_date", "company"}
    ),
    TemplateKey.BIRTHDAY: frozenset({"customer_name", "company"}),
    TemplateKey.ANNIVERSARY: frozenset({"customer_name", "company"}),
    TemplateKey.FOLLOW_UP: frozenset({"customer_name", "staff_name", "company"}),
    TemplateKey.CASE_UPDATE: frozenset(
        {"customer_name", "service", "stage", "number", "staff_name", "company"}
    ),
}
