"""Messaging choices (data-model.md messaging)."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class Channel(models.TextChoices):
    """Channels a channel account connects."""

    WHATSAPP = "WHATSAPP", _("WhatsApp")
    MESSENGER = "MESSENGER", _("Messenger")
    SMS = "SMS", _("SMS")
    EMAIL = "EMAIL", _("Email")


class InteractionChannel(models.TextChoices):
    """Timeline channels."""

    WHATSAPP = "WHATSAPP", _("WhatsApp")
    MESSENGER = "MESSENGER", _("Messenger")
    SMS = "SMS", _("SMS")
    EMAIL = "EMAIL", _("Email")
    CALL = "CALL", _("Call")
    MEETING = "MEETING", _("Meeting")
    NOTE = "NOTE", _("Note")
    SYSTEM = "SYSTEM", _("System")


CONVERSATION_CHANNELS = frozenset({InteractionChannel.WHATSAPP, InteractionChannel.MESSENGER})
# What staff write down by hand on a lead (prototype lead log), in the order the form offers them.
LOGGED_CHANNELS = (InteractionChannel.NOTE, InteractionChannel.CALL, InteractionChannel.MEETING)


class Direction(models.TextChoices):
    """Message direction; INTERNAL = never sent (notes)."""

    INBOUND = "INBOUND", _("Inbound")
    OUTBOUND = "OUTBOUND", _("Outbound")
    INTERNAL = "INTERNAL", _("Internal")


class MessageType(models.TextChoices):
    """Message content type."""

    TEXT = "TEXT", _("Text")
    IMAGE = "IMAGE", _("Image")
    DOCUMENT = "DOCUMENT", _("Document")
    AUDIO = "AUDIO", _("Voice note")
    VIDEO = "VIDEO", _("Video")
    TEMPLATE = "TEMPLATE", _("Template")
    STICKER = "STICKER", _("Sticker")
    LOCATION = "LOCATION", _("Location")
    CONTACT = "CONTACT", _("Contact")
    REACTION = "REACTION", _("Reaction")
    UNSUPPORTED = "UNSUPPORTED", _("Unsupported")


class DeliveryStatus(models.TextChoices):
    """Outbound delivery status; moves forward only."""

    QUEUED = "QUEUED", _("Queued")
    SENT = "SENT", _("Sent")
    DELIVERED = "DELIVERED", _("Delivered")
    READ = "READ", _("Read")
    FAILED = "FAILED", _("Failed")


DELIVERY_RANK = {
    DeliveryStatus.QUEUED: 0,
    DeliveryStatus.SENT: 1,
    DeliveryStatus.DELIVERED: 2,
    DeliveryStatus.READ: 3,
}


class OutboundStatus(models.TextChoices):
    """Outcome of an outbound send."""

    QUEUED = "QUEUED", _("Queued")
    SENT = "SENT", _("Sent")
    FAILED = "FAILED", _("Failed")
    SKIPPED_NO_CONSENT = "SKIPPED_NO_CONSENT", _("Skipped: no consent")
    SKIPPED_OUTSIDE_WINDOW = "SKIPPED_OUTSIDE_WINDOW", _("Skipped: outside the 24-hour window")


class Purpose(models.TextChoices):
    """Why an automated message is sent (consent applies to greetings and promotions)."""

    GREETING = "GREETING", _("Greeting")
    PROMOTIONAL = "PROMOTIONAL", _("Promotional")
    TRANSACTIONAL = "TRANSACTIONAL", _("Transactional")


class EventKind(models.TextChoices):
    """Inbound webhook event kinds."""

    MESSAGE = "MESSAGE", _("Message")
    STATUS = "STATUS", _("Status")
    ECHO = "ECHO", _("Echo")
    EDIT = "EDIT", _("Edit")
    DELETE = "DELETE", _("Delete")


class EventStatus(models.TextChoices):
    """Processing state of an inbound event."""

    PENDING = "PENDING", _("Pending")
    PROCESSED = "PROCESSED", _("Processed")
    FAILED = "FAILED", _("Failed")


class AttachmentKind(models.TextChoices):
    """Chat attachment kinds."""

    IMAGE = "IMAGE", _("Image")
    DOCUMENT = "DOCUMENT", _("Document")
    AUDIO = "AUDIO", _("Audio")
    VIDEO = "VIDEO", _("Video")


class DownloadStatus(models.TextChoices):
    """Inbound media download state."""

    PENDING = "PENDING", _("Pending")
    DONE = "DONE", _("Done")
    FAILED = "FAILED", _("Failed")


REPLY_WINDOW_HOURS = 24
MAX_MEDIA_BYTES = 16 * 1024 * 1024
MAX_SEND_ATTEMPTS = 5
STOP_KEYWORDS = frozenset({"STOP", "UNSUBSCRIBE"})
LABELS = {
    MessageType.STICKER: "Sticker sent",
    MessageType.LOCATION: "Location shared",
    MessageType.CONTACT: "Contact card shared",
    MessageType.REACTION: "Reacted to a message",
    MessageType.UNSUPPORTED: "Message type not supported",
}
