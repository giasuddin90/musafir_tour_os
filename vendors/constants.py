"""Vendor choices."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class VendorType(models.TextChoices):
    """Vendor directory types (FR-030)."""

    AIRLINE = "AIRLINE", _("Airline")
    CONSOLIDATOR = "CONSOLIDATOR", _("Consolidator")
    HOTEL = "HOTEL", _("Hotel")
    TRANSPORT = "TRANSPORT", _("Transport")
    VISA_PARTNER = "VISA_PARTNER", _("Visa partner")
    HOSPITAL = "HOSPITAL", _("Hospital")
    UNIVERSITY = "UNIVERSITY", _("University")
    UMRAH_AGENT = "UMRAH_AGENT", _("Saudi Umrah agent")
    TOUR_OPERATOR = "TOUR_OPERATOR", _("Tour operator")
    OTHER = "OTHER", _("Other")


class VendorBalanceDirection(models.TextChoices):
    """Opening balance direction."""

    MUSAFIR_OWES = "MUSAFIR_OWES", _("Musafir owes the vendor")
    VENDOR_OWES = "VENDOR_OWES", _("Vendor owes Musafir")


# Bootstrap icon per vendor type: the tile beside each name on the vendor list.
VENDOR_TYPE_ICONS: dict[str, str] = {
    VendorType.AIRLINE: "airplane",
    VendorType.CONSOLIDATOR: "diagram-3",
    VendorType.HOTEL: "building",
    VendorType.TRANSPORT: "bus-front",
    VendorType.VISA_PARTNER: "passport",
    VendorType.HOSPITAL: "hospital",
    VendorType.UNIVERSITY: "mortarboard",
    VendorType.UMRAH_AGENT: "moon-stars",
    VendorType.TOUR_OPERATOR: "map",
    VendorType.OTHER: "briefcase",
}
