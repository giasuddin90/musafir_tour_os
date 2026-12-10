"""Messaging models (data-model.md messaging)."""

from __future__ import annotations

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import Q
from django.urls import reverse

from audit.mixins import AuditedModel
from core.models import SoftDeleteModel, TimeStampedModel, UUIDModel
from core.querysets import SoftDeleteManager, SoftDeleteQuerySet
from core.validators import UUIDUploadTo
from messaging.querysets import ConversationQuerySet
from messaging.constants import (
    AttachmentKind,
    Channel,
    DeliveryStatus,
    Direction,
    DownloadStatus,
    EventKind,
    EventStatus,
    InteractionChannel,
    MessageType,
    OutboundStatus,
)

# Channels whose provider posts events to a webhook, and the URL that receives them.
WEBHOOK_URL_NAMES: dict[str, str] = {
    Channel.WHATSAPP: "messaging:webhook-whatsapp",
    Channel.MESSENGER: "messaging:webhook-messenger",
}


class ChannelAccount(TimeStampedModel, AuditedModel):
    """A connected WhatsApp number or Messenger page. Secrets live in env (`env_prefix`)."""

    channel = models.CharField(max_length=10, choices=Channel.choices)
    display_name = models.CharField(max_length=100)
    external_id = models.CharField(
        max_length=64, blank=True, help_text="WhatsApp phone-number id or Facebook page id."
    )
    branch = models.ForeignKey(
        "company.Branch",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="channel_accounts",
    )
    env_prefix = models.CharField(
        max_length=30, help_text="e.g. WA_MAIN → WA_MAIN_ACCESS_TOKEN, WA_MAIN_APP_SECRET …"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["channel", "display_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["channel", "external_id"],
                condition=~Q(external_id=""),
                name="messaging_channelaccount_unique_external_id",
            )
        ]

    def __str__(self) -> str:
        return f"{self.display_name} ({self.get_channel_display()})"

    def webhook_path(self) -> str:
        """The path Meta posts this channel's events to ("" for channels without a webhook)."""
        name = WEBHOOK_URL_NAMES.get(self.channel)
        return reverse(name, args=[self.pk]) if name and self.pk else ""


class Conversation(UUIDModel):
    """One ongoing chat between one contact and one channel account; never deleted."""

    channel_account = models.ForeignKey(
        ChannelAccount, on_delete=models.PROTECT, related_name="conversations"
    )
    contact_external_id = models.CharField(max_length=64)
    # Snapshot: name at first contact; the customer's name is the source of truth once linked.
    contact_name = models.CharField(max_length=150, blank=True)
    customer = models.ForeignKey(
        "customers.Customer",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="conversations",
    )
    branch = models.ForeignKey(
        "company.Branch", on_delete=models.PROTECT, related_name="conversations"
    )

    objects = ConversationQuerySet.as_manager()

    class Meta:
        permissions = [
            ("view_unassigned_conversation", "Can see and take unassigned WhatsApp/Messenger chats")
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["channel_account", "contact_external_id"],
                name="messaging_conversation_one_per_contact",
            )
        ]

    def __str__(self) -> str:
        return f"{self.display_name} · {self.channel_account.get_channel_display()}"

    @property
    def channel(self) -> str:
        """WHATSAPP or MESSENGER."""
        return self.channel_account.channel

    @property
    def display_name(self) -> str:
        """The customer's name once linked, else the channel profile name."""
        if self.customer_id:
            return self.customer.name
        return self.contact_name or self.contact_external_id


class ConversationRead(TimeStampedModel):
    """Per-user read marker (FR-019f)."""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversation_reads"
    )
    last_read_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "user"], name="messaging_conversationread_once_per_user"
            )
        ]


class InteractionQuerySet(SoftDeleteQuerySet):
    """Timeline rows."""


class Interaction(SoftDeleteModel):
    """A timeline row: a channel message, call or note. Channel messages are never deleted."""

    customer = models.ForeignKey(
        "customers.Customer",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="interactions",
    )
    lead = models.ForeignKey(
        "crm.Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="interactions"
    )
    conversation = models.ForeignKey(
        Conversation, null=True, blank=True, on_delete=models.PROTECT, related_name="messages"
    )
    channel = models.CharField(max_length=10, choices=InteractionChannel.choices)
    direction = models.CharField(max_length=10, choices=Direction.choices)
    message_type = models.CharField(max_length=12, choices=MessageType.choices, blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="authored_interactions",
    )
    body = models.TextField(blank=True)
    documents = models.ManyToManyField(
        "customers.CustomerDocument", blank=True, related_name="interactions"
    )
    provider_message_id = models.CharField(max_length=128, blank=True, db_index=True)
    delivery_status = models.CharField(max_length=10, choices=DeliveryStatus.choices, blank=True)
    # The time the sender sent it (provider timestamp), not arrival time.
    occurred_at = models.DateTimeField(db_index=True)
    edited_at = models.DateTimeField(null=True, blank=True)
    deleted_by_customer_at = models.DateTimeField(null=True, blank=True)

    objects = SoftDeleteManager.from_queryset(InteractionQuerySet)()  # type: ignore[misc,assignment]

    all_objects = SoftDeleteManager.from_queryset(InteractionQuerySet)(include_deleted=True)  # type: ignore[misc,assignment]  # noqa: E501

    class Meta:
        ordering = ["occurred_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "provider_message_id"],
                condition=~Q(provider_message_id=""),
                name="messaging_interaction_once_per_message",
            )
        ]
        indexes = [
            models.Index(fields=["conversation", "occurred_at"], name="messaging_msg_conv_time")
        ]

    def __str__(self) -> str:
        return f"{self.channel} {self.direction} {self.occurred_at:%Y-%m-%d %H:%M}"

    @property
    def is_channel_message(self) -> bool:
        """WhatsApp/Messenger messages in a conversation cannot be edited or deleted by staff."""
        return self.conversation_id is not None and self.channel in (
            InteractionChannel.WHATSAPP,
            InteractionChannel.MESSENGER,
        )


class InboundEvent(TimeStampedModel):
    """A raw webhook item, stored before processing so nothing is lost (research R7)."""

    channel_account = models.ForeignKey(
        ChannelAccount, on_delete=models.PROTECT, related_name="inbound_events"
    )
    kind = models.CharField(max_length=10, choices=EventKind.choices)
    # Unique: Meta retries are idempotent.
    provider_event_id = models.CharField(max_length=200, unique=True)
    raw_payload = models.JSONField(default=dict)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=EventStatus.choices, default=EventStatus.PENDING, db_index=True
    )
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-received_at"]

    def __str__(self) -> str:
        return f"{self.kind} {self.provider_event_id}"


class MessageAttachment(TimeStampedModel):
    """A file in a chat (private, under media/messages/); saved to the vault only on request."""

    interaction = models.ForeignKey(
        Interaction, on_delete=models.CASCADE, related_name="attachments"
    )
    kind = models.CharField(max_length=10, choices=AttachmentKind.choices)
    provider_media_id = models.CharField(max_length=1000, blank=True)
    file = models.FileField(upload_to=UUIDUploadTo("messages"), blank=True)
    original_name = models.CharField(max_length=255, blank=True)
    mime_type = models.CharField(max_length=100, blank=True)
    size_bytes = models.PositiveIntegerField(null=True, blank=True)
    download_status = models.CharField(
        max_length=10, choices=DownloadStatus.choices, default=DownloadStatus.PENDING
    )
    saved_document = models.ForeignKey(
        "customers.CustomerDocument",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="source_attachments",
    )

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return self.original_name or f"{self.kind} {self.pk}"


class OutboundMessage(TimeStampedModel):
    """One attempt to deliver a message (automated, shared document or staff reply)."""

    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.PROTECT, related_name="outbound_messages"
    )
    interaction = models.OneToOneField(
        Interaction, null=True, blank=True, on_delete=models.PROTECT, related_name="outbound"
    )
    template = models.ForeignKey(
        "company.MessageTemplate",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="outbound_messages",
    )
    channel = models.CharField(max_length=10, choices=Channel.choices)
    rendered_body = models.TextField(blank=True)
    # Snapshot of the WhatsApp template parameters in placeholder order (research R8).
    template_params = models.JSONField(default=list, blank=True)
    content_type = models.ForeignKey(
        ContentType, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    object_id = models.CharField(max_length=64, blank=True)
    context_object = GenericForeignKey("content_type", "object_id")
    status = models.CharField(
        max_length=25, choices=OutboundStatus.choices, default=OutboundStatus.QUEUED, db_index=True
    )
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    fallback_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="fallbacks"
    )
    # The occasion an automated message belongs to (e.g. birthday at 09:00); null for replies/shares.
    scheduled_for = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["content_type", "object_id"], name="messaging_outbound_ctx_idx")
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["template", "customer", "content_type", "object_id", "scheduled_for"],
                condition=Q(scheduled_for__isnull=False),
                name="messaging_outboundmessage_once_per_occasion",
            )
        ]

    def __str__(self) -> str:
        return f"{self.channel} → {self.customer} ({self.status})"


__all__ = [
    "ChannelAccount",
    "Conversation",
    "ConversationRead",
    "Interaction",
    "OutboundMessage",
    "AttachmentKind",
    "DownloadStatus",
    "EventKind",
    "EventStatus",
    "UUIDUploadTo",
]
