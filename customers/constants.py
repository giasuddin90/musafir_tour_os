"""Customer choices."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class CustomerType(models.TextChoices):
    """Individual, family group or corporate (FR-024)."""

    INDIVIDUAL = "INDIVIDUAL", _("Individual")
    FAMILY = "FAMILY", _("Family group")
    CORPORATE = "CORPORATE", _("Corporate")


class Gender(models.TextChoices):
    """Traveller gender as in the passport."""

    MALE = "M", _("Male")
    FEMALE = "F", _("Female")
    OTHER = "X", _("Other")


class Relation(models.TextChoices):
    """Traveller relation to the customer."""

    SELF = "SELF", _("Self")
    SPOUSE = "SPOUSE", _("Spouse")
    CHILD = "CHILD", _("Child")
    PARENT = "PARENT", _("Parent")
    EMPLOYEE = "EMPLOYEE", _("Employee")
    OTHER = "OTHER", _("Other")


class DocType(models.TextChoices):
    """Document vault types (FR-027)."""

    PASSPORT = "PASSPORT", _("Passport")
    PHOTO = "PHOTO", _("Photo")
    NID = "NID", _("NID")
    BANK_STATEMENT = "BANK_STATEMENT", _("Bank statement")
    VISA = "VISA", _("Visa")
    OTHER = "OTHER", _("Other")


IDENTITY_DOC_TYPES = frozenset({DocType.PASSPORT, DocType.NID, DocType.VISA, DocType.PHOTO})

# Types that carry an expiry date; the upload form asks for one only for these.
EXPIRING_DOC_TYPES = frozenset({DocType.PASSPORT, DocType.VISA, DocType.OTHER})

# Bootstrap Icons name per type, for the upload chips and the document lists.
DOC_TYPE_ICONS: dict[str, str] = {
    DocType.PASSPORT: "passport",
    DocType.PHOTO: "person-bounding-box",
    DocType.NID: "person-vcard",
    DocType.BANK_STATEMENT: "bank",
    DocType.VISA: "postcard",
    DocType.OTHER: "file-earmark-text",
}


class ConsentChannel(models.TextChoices):
    """Channels a customer can consent to."""

    WHATSAPP = "WHATSAPP", _("WhatsApp")
    SMS = "SMS", _("SMS")
    EMAIL = "EMAIL", _("Email")


class ConsentStatus(models.TextChoices):
    """Latest row wins."""

    GRANTED = "GRANTED", _("Granted")
    WITHDRAWN = "WITHDRAWN", _("Withdrawn")


class ConsentSource(models.TextChoices):
    """Where the consent came from."""

    FORM = "FORM", _("Form")
    VERBAL = "VERBAL", _("Verbal")
    INBOUND_MESSAGE = "INBOUND_MESSAGE", _("Inbound message")
    STOP_KEYWORD = "STOP_KEYWORD", _("STOP keyword")


class MatchedOn(models.TextChoices):
    """Identifier behind a possible duplicate."""

    PHONE = "PHONE", _("Phone")
    EMAIL = "EMAIL", _("Email")
    PASSPORT = "PASSPORT", _("Passport")
    NID = "NID", _("NID")


class DuplicateStatus(models.TextChoices):
    """Resolution of a possible duplicate."""

    OPEN = "OPEN", _("Open")
    MERGED = "MERGED", _("Merged")
    NOT_DUPLICATE = "NOT_DUPLICATE", _("Not a duplicate")


class BalanceDirection(models.TextChoices):
    """Opening balance direction (FR-026a)."""

    CUSTOMER_OWES = "CUSTOMER_OWES", _("Customer owes Musafir")
    MUSAFIR_OWES = "MUSAFIR_OWES", _("Musafir owes the customer")


class CustomerSort(models.TextChoices):
    """Orders the customer list offers; recent activity is the default."""

    ACTIVITY = "activity", _("Recent activity")
    NAME = "name", _("Name A–Z")
    NAME_DESC = "-name", _("Name Z–A")
    NEWEST = "newest", _("Newest added")
    OLDEST = "oldest", _("Oldest added")
