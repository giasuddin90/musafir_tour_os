"""CRM choices (research R11)."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class LeadStage(models.TextChoices):
    """Pipeline stages."""

    NEW = "NEW", _("New")
    CONTACTED = "CONTACTED", _("Contacted")
    REQUIREMENT_COLLECTED = "REQUIREMENT_COLLECTED", _("Requirement collected")
    QUALIFIED = "QUALIFIED", _("Qualified")
    OFFER_SENT = "OFFER_SENT", _("Offer sent")
    FOLLOW_UP = "FOLLOW_UP", _("Follow-up / negotiation")
    WON = "WON", _("Won")
    LOST = "LOST", _("Lost")


OPEN_STAGES = [
    LeadStage.NEW,
    LeadStage.CONTACTED,
    LeadStage.REQUIREMENT_COLLECTED,
    LeadStage.QUALIFIED,
    LeadStage.OFFER_SENT,
    LeadStage.FOLLOW_UP,
]
CLOSED_STAGES = [LeadStage.WON, LeadStage.LOST]


class LeadScore(models.TextChoices):
    """Manual score (AI scoring later)."""

    HOT = "HOT", _("Hot")
    WARM = "WARM", _("Warm")
    COLD = "COLD", _("Cold")


class ScoreSource(models.TextChoices):
    """Who set the score."""

    MANUAL = "MANUAL", _("Manual")


class LeadSource(models.TextChoices):
    """Lead source channel (WhatsApp/Messenger are automatic in Release 1)."""

    WHATSAPP = "WHATSAPP", _("WhatsApp")
    MESSENGER = "MESSENGER", _("Messenger")
    PHONE = "PHONE", _("Phone call")
    WALK_IN = "WALK_IN", _("Walk-in")
    WEBSITE = "WEBSITE", _("Website")
    INSTAGRAM = "INSTAGRAM", _("Instagram")
    EMAIL = "EMAIL", _("Email")
    REFERRAL = "REFERRAL", _("Referral")
    OTHER = "OTHER", _("Other")


AUTO_SOURCES = [LeadSource.WHATSAPP, LeadSource.MESSENGER]
MANUAL_SOURCES = [c for c in LeadSource.values if c not in AUTO_SOURCES]


class LeadService(models.TextChoices):
    """Service a lead asks about."""

    AIR_TICKET = "AIR_TICKET", _("Air ticket")
    VISA = "VISA", _("Visa")
    TOUR = "TOUR", _("Tour package")
    HOTEL = "HOTEL", _("Hotel")
    HAJJ_UMRAH = "HAJJ_UMRAH", _("Hajj / Umrah")
    MEDICAL = "MEDICAL", _("Medical")
    STUDY = "STUDY", _("Study abroad")
    CORPORATE = "CORPORATE", _("Corporate travel")


class AssignmentStrategy(models.TextChoices):
    """How a rule picks the owner."""

    MANUAL = "MANUAL", _("Manual (leave unassigned)")
    ROUND_ROBIN = "ROUND_ROBIN", _("Round robin")
    FIXED_USER = "FIXED_USER", _("Fixed user")


class FollowUpChannel(models.TextChoices):
    """How the follow-up is done."""

    CALL = "CALL", _("Call")
    WHATSAPP = "WHATSAPP", _("WhatsApp")
    MESSENGER = "MESSENGER", _("Messenger")
    EMAIL = "EMAIL", _("Email")
    MEETING = "MEETING", _("Meeting")


class FollowUpStatus(models.TextChoices):
    """Follow-up state (overdue is derived)."""

    PENDING = "PENDING", _("Pending")
    DONE = "DONE", _("Done")
    CANCELLED = "CANCELLED", _("Cancelled")


class ChangeReason:
    """Reasons written on `LeadStageChange.reason`."""

    ASSIGNED = "ASSIGNED"
    REASSIGNED = "REASSIGNED"
    TAKEN = "TAKEN"
    AUTO_INVOICE_CONFIRMED = "AUTO_INVOICE_CONFIRMED"
    REOPENED = "REOPENED"
    CREATED = "CREATED"
