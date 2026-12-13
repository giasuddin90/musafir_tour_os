"""Messaging services (contracts/services.md messaging.services, contracts/providers.md rules)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.core.paginator import Page, Paginator
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy

from company.constants import TemplateChannel
from company.services import render_template
from core.constants import NotificationKind
from core.exceptions import DomainError
from core.services import notify
from messaging.constants import (
    MAX_SEND_ATTEMPTS,
    Channel,
    Direction,
    InteractionChannel,
    LOGGED_CHANNELS,
    OutboundStatus,
    Purpose,
    REPLY_WINDOW_HOURS,
)
from messaging.models import ChannelAccount, Conversation, Interaction, OutboundMessage

# --------------------------------------------------------------------------- timeline


def log_interaction(
    customer: Any,
    channel: str,
    body: str,
    by_user: Any = None,
    *,
    direction: str = Direction.INTERNAL,
    lead: Any = None,
    occurred_at: dt.datetime | None = None,
) -> Interaction:
    """Log a call, note or system event on the customer timeline."""
    interaction = Interaction(
        customer=customer,
        channel=channel,
        direction=direction,
        author=by_user,
        body=body,
        occurred_at=occurred_at or timezone.now(),
    )
    if lead is not None and hasattr(interaction, "lead"):
        interaction.lead = lead
    interaction.save()
    return interaction


def timeline(customer: Any, page: int | str | None = 1, per_page: int = 25) -> Page:
    """Messages, calls and notes of the customer, newest first (FR-019)."""
    qs = (
        Interaction.objects.filter(customer=customer)
        .select_related("author", "conversation__channel_account")
        .prefetch_related("attachments")
        .order_by("-occurred_at", "-id")
    )
    return Paginator(qs, per_page).get_page(page)


def logged_on_lead(lead: Any, limit: int = 50) -> list[Interaction]:
    """Calls, meetings and notes staff wrote on a lead (not chat messages), newest first."""
    return list(
        Interaction.objects.filter(
            lead=lead, conversation__isnull=True, channel__in=LOGGED_CHANNELS
        )
        .select_related("author")
        .order_by("-occurred_at", "-id")[:limit]
    )


# --------------------------------------------------------------------------- window helpers


def last_inbound_at(customer: Any, channel: str = Channel.WHATSAPP) -> dt.datetime | None:
    """Time of the customer's latest inbound message on `channel` (sender time)."""
    value: dt.datetime | None = Interaction.objects.filter(
        customer=customer, channel=channel, direction=Direction.INBOUND
    ).aggregate(last=Max("occurred_at"))["last"]
    return value


def window_open(last_inbound: dt.datetime | None, now: dt.datetime | None = None) -> bool:
    """True when the 24-hour free-reply window is open."""
    if last_inbound is None:
        return False
    return (now or timezone.now()) < last_inbound + dt.timedelta(hours=REPLY_WINDOW_HOURS)


def whatsapp_account_for(customer: Any) -> ChannelAccount | None:
    """The WhatsApp account to use: the customer's conversation account, else any active one."""
    conversation = (
        Conversation.objects.filter(customer=customer, channel_account__channel=Channel.WHATSAPP)
        .select_related("channel_account")
        .first()
    )
    if conversation is not None:
        return conversation.channel_account
    return ChannelAccount.objects.filter(channel=Channel.WHATSAPP, is_active=True).first()


def whatsapp_recipient(customer: Any) -> str:
    """WhatsApp recipient id: the stored wa_id, else the phone digits."""
    return str(customer.whatsapp_id or (customer.primary_phone or "").lstrip("+"))


# --------------------------------------------------------------------------- automated sends


def _context_fields(context_object: Any) -> dict[str, Any]:
    if context_object is None:
        return {}
    return {
        "content_type": ContentType.objects.get_for_model(type(context_object)),
        "object_id": str(context_object.pk),
    }


def _queue(outbound: OutboundMessage) -> None:
    from messaging.tasks import send_outbound_message

    transaction.on_commit(lambda: send_outbound_message.delay(outbound.pk))


def send_to_customer(
    customer: Any,
    template_key: str,
    context: dict[str, Any],
    context_object: Any = None,
    *,
    purpose: str,
    channel: str | None = None,
    scheduled_for: dt.datetime | None = None,
) -> OutboundMessage:
    """Send an automated or shared message following the sending rules (contracts/providers.md).

    WhatsApp first (free text inside the 24-hour window, approved template outside), SMS fallback;
    greetings and promotions need consent; transactional messages are allowed unless sent by email
    to a customer without an address.
    """
    from customers.services import has_consent, is_withdrawn

    needs_consent = purpose in (Purpose.GREETING, Purpose.PROMOTIONAL)
    ctx = _context_fields(context_object if context_object is not None else customer)
    base = {"customer": customer, "scheduled_for": scheduled_for, **ctx}

    if channel == Channel.EMAIL:
        email = render_template(template_key, TemplateChannel.EMAIL, context)
        status = OutboundStatus.QUEUED
        if not customer.email or (
            needs_consent and not has_consent(customer, TemplateChannel.EMAIL)
        ):
            status = OutboundStatus.SKIPPED_NO_CONSENT
        outbound = OutboundMessage.objects.create(
            channel=Channel.EMAIL,
            template=email.template,
            rendered_body=f"{email.subject}\n\n{email.body}",
            status=status,
            **base,
        )
        if status == OutboundStatus.QUEUED:
            _queue(outbound)
        return outbound

    wa_allowed = (
        has_consent(customer, TemplateChannel.WHATSAPP)
        if needs_consent
        else not is_withdrawn(customer, TemplateChannel.WHATSAPP)
    )
    if channel in (None, Channel.WHATSAPP) and whatsapp_recipient(customer) and wa_allowed:
        inside = window_open(last_inbound_at(customer, Channel.WHATSAPP))
        rendered: Any = None
        if not inside:
            try:
                rendered = render_template(template_key, TemplateChannel.WHATSAPP, context)
            except DomainError:
                rendered = None
        if inside:
            try:
                rendered = render_template(template_key, TemplateChannel.WHATSAPP, context)
            except DomainError:
                rendered = render_template(template_key, TemplateChannel.SMS, context)
            outbound = OutboundMessage.objects.create(
                channel=Channel.WHATSAPP, template=None, rendered_body=rendered.body, **base
            )
            _queue(outbound)
            return outbound
        if rendered is not None and rendered.whatsapp_template_name:
            outbound = OutboundMessage.objects.create(
                channel=Channel.WHATSAPP,
                template=rendered.template,
                rendered_body=rendered.body,
                template_params=rendered.params,
                **base,
            )
            _queue(outbound)
            return outbound
        skipped = OutboundMessage.objects.create(
            channel=Channel.WHATSAPP, status=OutboundStatus.SKIPPED_OUTSIDE_WINDOW, **base
        )
        return _sms_fallback(skipped, template_key, context, needs_consent) or skipped

    if needs_consent and not wa_allowed and not has_consent(customer, TemplateChannel.SMS):
        return OutboundMessage.objects.create(
            channel=Channel.WHATSAPP, status=OutboundStatus.SKIPPED_NO_CONSENT, **base
        )
    sms = _sms_fallback(None, template_key, context, needs_consent, base=base)
    if sms is not None:
        return sms
    return OutboundMessage.objects.create(
        channel=Channel.SMS, status=OutboundStatus.SKIPPED_NO_CONSENT, **base
    )


def _sms_fallback(
    original: OutboundMessage | None,
    template_key: str,
    context: dict[str, Any],
    needs_consent: bool,
    base: dict[str, Any] | None = None,
) -> OutboundMessage | None:
    """Queue an SMS for a WhatsApp message that could not be sent; None when not possible."""
    from customers.services import has_consent, is_withdrawn

    customer = original.customer if original is not None else base["customer"]  # type: ignore[index]
    if not customer.primary_phone:
        return None
    if needs_consent and not has_consent(customer, TemplateChannel.SMS):
        return None
    if not needs_consent and is_withdrawn(customer, TemplateChannel.SMS):
        return None
    try:
        rendered = render_template(template_key, TemplateChannel.SMS, context)
    except DomainError:
        return None
    fields = base or {
        "customer": customer,
        "content_type": original.content_type if original else None,
        "object_id": original.object_id if original else "",
        "scheduled_for": None,
    }
    if original is not None:
        fields = {**fields, "scheduled_for": None}
    outbound = OutboundMessage.objects.create(
        channel=Channel.SMS,
        template=rendered.template,
        rendered_body=rendered.body,
        fallback_of=original,
        **fields,
    )
    _queue(outbound)
    return outbound


# --------------------------------------------------------------------------- delivery


def _provider_send(outbound: OutboundMessage) -> Any:
    """Call the right provider for one outbound message."""
    from messaging.providers import get_outbound, get_sms
    from messaging.providers.email import send_email

    customer = outbound.customer
    if outbound.channel == Channel.SMS:
        return get_sms().send(customer.primary_phone, outbound.rendered_body)
    if outbound.channel == Channel.EMAIL:
        subject, _sep, body = outbound.rendered_body.partition("\n\n")
        return send_email(customer.email, subject, body)
    interaction = outbound.interaction
    if interaction is not None and interaction.conversation is not None:
        account = interaction.conversation.channel_account
        recipient = interaction.conversation.contact_external_id
        provider = get_outbound(account.channel)
    else:
        account = whatsapp_account_for(customer)  # type: ignore[assignment]
        recipient = whatsapp_recipient(customer)
        provider = get_outbound(Channel.WHATSAPP)
    if outbound.template_id:
        assert outbound.template is not None
        return provider.send_template(
            account,
            recipient,
            outbound.template.whatsapp_template_name,
            list(outbound.template_params),
        )
    if interaction is not None:
        attachment = interaction.attachments.first()
        if attachment is not None and attachment.file:
            with attachment.file.open("rb") as handle:
                return provider.send_media(
                    account,
                    recipient,
                    attachment.kind,
                    handle,
                    attachment.original_name,
                    interaction.body,
                )
        return provider.send_text(account, recipient, interaction.body)
    return provider.send_text(account, recipient, outbound.rendered_body)


def deliver_outbound(outbound_id: int) -> str:
    """Make one delivery attempt. Returns SENT, RETRY or FAILED (the task decides on retries)."""
    with transaction.atomic():
        outbound = (
            OutboundMessage.objects.select_for_update(of=("self",))
            .select_related("customer", "template", "interaction__conversation__channel_account")
            .get(pk=outbound_id)
        )
        if outbound.status != OutboundStatus.QUEUED:
            return str(outbound.status)
        outbound.attempts += 1
        outbound.save(update_fields=["attempts", "updated_at"])
    result = _provider_send(outbound)
    if result.ok:
        mark_outbound_sent(outbound, result.provider_message_id or "")
        return "SENT"
    outbound.last_error = f"{result.error_code or 'ERROR'}: {result.error_message}".strip()[:500]
    outbound.save(update_fields=["last_error", "updated_at"])
    if result.retryable and outbound.attempts < MAX_SEND_ATTEMPTS:
        return "RETRY"
    mark_outbound_failed(outbound)
    return "FAILED"


def mark_outbound_sent(outbound: OutboundMessage, provider_message_id: str) -> None:
    """Record a successful send (and the provider id on the conversation message)."""
    from messaging.constants import DeliveryStatus

    outbound.status = OutboundStatus.SENT
    outbound.sent_at = timezone.now()
    outbound.save(update_fields=["status", "sent_at", "updated_at"])
    interaction = outbound.interaction
    if interaction is not None:
        interaction.provider_message_id = provider_message_id
        if interaction.delivery_status in ("", DeliveryStatus.QUEUED, DeliveryStatus.FAILED):
            interaction.delivery_status = DeliveryStatus.SENT
        interaction.save(update_fields=["provider_message_id", "delivery_status", "updated_at"])


def mark_outbound_failed(outbound: OutboundMessage) -> None:
    """Final failure: log on the timeline, notify, and fall back to SMS for automated WhatsApp."""
    from messaging.constants import DeliveryStatus

    outbound.status = OutboundStatus.FAILED
    outbound.save(update_fields=["status", "updated_at"])
    interaction = outbound.interaction
    customer = outbound.customer
    if interaction is not None:
        interaction.delivery_status = DeliveryStatus.FAILED
        interaction.save(update_fields=["delivery_status", "updated_at"])
        recipient = interaction.author or customer.owner
        url = f"/inbox/{interaction.conversation_id}/" if interaction.conversation_id else ""
        notify(
            recipient,
            NotificationKind.MESSAGE_FAILED,
            f"Reply to {customer.name} failed: {outbound.last_error}",
            url,
            dedupe_key=f"outbound-failed:{outbound.pk}",
        )
        return
    log_interaction(
        customer,
        InteractionChannel.SYSTEM,
        f"{outbound.get_channel_display()} message failed: {outbound.last_error}",
    )
    notify(
        customer.owner,
        NotificationKind.MESSAGE_FAILED,
        f"Message to {customer.name} failed on {outbound.get_channel_display()}",
        f"/customers/{customer.pk}/",
        dedupe_key=f"outbound-failed:{outbound.pk}",
    )
    if outbound.channel == Channel.WHATSAPP and outbound.fallback_of_id is None:
        _sms_copy(outbound)


def _sms_copy(original: OutboundMessage) -> OutboundMessage | None:
    """SMS fallback for a failed automated WhatsApp message, reusing its English text."""
    from customers.services import is_withdrawn

    customer = original.customer
    if not customer.primary_phone or not original.rendered_body:
        return None
    if is_withdrawn(customer, TemplateChannel.SMS):
        return None
    outbound = OutboundMessage.objects.create(
        customer=customer,
        channel=Channel.SMS,
        rendered_body=original.rendered_body,
        content_type=original.content_type,
        object_id=original.object_id,
        fallback_of=original,
    )
    _queue(outbound)
    return outbound


# =========================================================================== conversations inbox
# FR-019a–FR-019h, research R25, contracts/services.md messaging.services


def get_or_create_conversation(
    account: ChannelAccount, contact_id: str, contact_name: str = ""
) -> Conversation:
    """The one conversation for (account, contact), row-locked."""
    from company.models import Branch

    with transaction.atomic():
        conversation = (
            Conversation.objects.select_for_update(of=("self",))
            .filter(channel_account=account, contact_external_id=contact_id)
            .first()
        )
        if conversation is not None:
            return conversation
        branch = account.branch or Branch.objects.filter(is_active=True).order_by("id").first()
        try:
            with transaction.atomic():
                return Conversation.objects.create(
                    channel_account=account,
                    contact_external_id=contact_id,
                    contact_name=contact_name[:150],
                    branch=branch,
                )
        except IntegrityError:
            return Conversation.objects.get(channel_account=account, contact_external_id=contact_id)


def conversation_lead(conversation: Conversation) -> Any:
    """The customer's open lead shown beside the conversation."""
    if not conversation.customer_id:
        return None
    from crm.models import Lead

    return (
        Lead.objects.open()
        .filter(customer_id=conversation.customer_id)
        .order_by("-created_at")
        .first()
    )


def conversation_owner(conversation: Conversation) -> Any:
    """Derived owner: the open lead's owner, else the customer's owner, else None (unassigned)."""
    lead = conversation_lead(conversation)
    if lead is not None and lead.owner_id:
        return lead.owner
    return conversation.customer.owner if conversation.customer_id else None


def append_inbound_message(conversation: Conversation, msg: Any, lead: Any) -> Interaction | None:
    """Store one inbound message once (by provider id); queue its media downloads."""
    from messaging.constants import LABELS, MAX_MEDIA_BYTES, DownloadStatus, MessageType
    from messaging.models import MessageAttachment

    if Interaction.all_objects.filter(
        conversation=conversation, provider_message_id=msg.provider_message_id
    ).exists():
        return None
    body = msg.text or ""
    if not body and msg.message_type in LABELS:
        body = LABELS[msg.message_type]
    interaction = Interaction.objects.create(
        customer=conversation.customer,
        lead=lead,
        conversation=conversation,
        channel=conversation.channel_account.channel,
        direction=Direction.INBOUND,
        message_type=msg.message_type or MessageType.TEXT,
        body=body,
        provider_message_id=msg.provider_message_id,
        occurred_at=msg.sent_at,
    )
    for item in msg.attachments:
        too_big = item.size_bytes is not None and item.size_bytes > MAX_MEDIA_BYTES
        attachment = MessageAttachment.objects.create(
            interaction=interaction,
            kind=item.kind,
            provider_media_id=item.provider_media_id or item.url,
            original_name=(item.filename or "")[:255],
            mime_type=item.mime_type,
            size_bytes=item.size_bytes,
            download_status=DownloadStatus.FAILED if too_big else DownloadStatus.PENDING,
        )
        if too_big:
            interaction.body = (interaction.body + "\n[File too large to download]").strip()
            interaction.save(update_fields=["body", "updated_at"])
            continue
        from messaging.tasks import download_message_media

        transaction.on_commit(lambda pk=attachment.pk: download_message_media.delay(pk))  # type: ignore[misc]
    return interaction


def notify_new_message(conversation: Conversation) -> int:
    """Notify the owner (or pick-up users) once per unread conversation (FR-019f)."""
    owner = conversation_owner(conversation)
    name = conversation.display_name
    url = f"/inbox/{conversation.pk}/"
    if owner is not None:
        users = [owner]
    else:
        from crm.services import pickup_users

        users = pickup_users(conversation.branch)
    count = 0
    for user in users:
        if notify(
            user,
            NotificationKind.NEW_MESSAGE,
            f"New message from {name}",
            url,
            f"conv:{conversation.pk}:{user.pk}",
        ):
            count += 1
    return count


def download_media(attachment_id: int) -> str:
    """Download inbound media into private storage (`media/messages/`). Returns DONE or RETRY/FAILED."""
    from django.core.files.base import ContentFile

    from messaging.constants import MAX_MEDIA_BYTES, DownloadStatus
    from messaging.models import MessageAttachment
    from messaging.providers import get_outbound

    attachment = MessageAttachment.objects.select_related(
        "interaction__conversation__channel_account"
    ).get(pk=attachment_id)
    if attachment.download_status == DownloadStatus.DONE:
        return "DONE"
    conversation = attachment.interaction.conversation
    assert conversation is not None
    account = conversation.channel_account
    media = get_outbound(account.channel).fetch_media(account, attachment.provider_media_id)
    if len(media.content) > MAX_MEDIA_BYTES:
        attachment.download_status = DownloadStatus.FAILED
        attachment.save(update_fields=["download_status", "updated_at"])
        return "FAILED"
    name = attachment.original_name or media.filename
    attachment.file.save(name or "file", ContentFile(media.content), save=False)
    attachment.original_name = name
    attachment.mime_type = attachment.mime_type or media.mime_type
    attachment.size_bytes = len(media.content)
    attachment.download_status = DownloadStatus.DONE
    attachment.save()
    return "DONE"


def conversation_last_inbound(conversation: Conversation) -> dt.datetime | None:
    """Sender time of the latest inbound message."""
    value: dt.datetime | None = conversation.messages.filter(direction=Direction.INBOUND).aggregate(
        last=Max("occurred_at")
    )["last"]
    return value


def inbox(user: Any, filters: dict[str, Any], page: Any = 1, per_page: int = 25) -> Page:
    """Conversations the user may see, newest activity first (FR-019b)."""
    from django.db.models import Exists, OuterRef, Q

    qs = (
        Conversation.objects.visible_to(user)
        .with_inbox_fields(user)
        .select_related("customer", "channel_account")
    )
    channel = filters.get("channel")
    if channel:
        qs = qs.filter(channel_account__channel=channel)
    if filters.get("unread"):
        qs = qs.filter(unread_count__gt=0)
    if filters.get("mine"):
        qs = qs.filter(derived_owner_id=user.pk)
    if filters.get("unassigned"):
        qs = qs.filter(derived_owner_id__isnull=True)
    if filters.get("stage"):
        qs = qs.filter(lead_stage=filters["stage"])
    since = filters.get("since")
    if since:
        qs = qs.filter(last_message_at__gt=since)
    q = (filters.get("q") or "").strip()
    if q:
        from customers.normalise import normalise_phone

        cond: Any = (
            Q(customer__name__icontains=q)
            | Q(contact_name__icontains=q)
            | Q(contact_external_id__icontains=q)
        )
        phone = normalise_phone(q) if any(ch.isdigit() for ch in q) else ""
        if phone:
            cond |= Q(customer__primary_phone=phone)
        cond = cond | Exists(
            Interaction.objects.filter(conversation=OuterRef("pk"), body__icontains=q)
        )
        qs = qs.filter(cond)
    qs = qs.order_by(models_desc("last_message_at"), "-created_at")
    return Paginator(qs, per_page).get_page(page)


def models_desc(field: str) -> Any:
    """Order newest first with empty values last (same on SQLite and PostgreSQL)."""
    from django.db.models import F

    return F(field).desc(nulls_last=True)


def unread_total(user: Any) -> int:
    """Sum of unread messages over the user's conversations (sidebar badge)."""
    from django.db.models import Sum

    if (
        user is None
        or not user.is_authenticated
        or not user.has_perm("messaging.view_conversation")
    ):
        return 0
    total = (
        Conversation.objects.visible_to(user)
        .with_inbox_fields(user)
        .aggregate(t=Sum("unread_count"))["t"]
    )
    return int(total or 0)


def conversation_messages(
    conversation: Conversation,
    user: Any,
    after_id: int | None = None,
    before_id: int | None = None,
    limit: int = 50,
) -> list[Interaction]:
    """Messages oldest→newest by sender time; `after_id` for polling, `before_id` for "Load earlier"."""
    qs = (
        Interaction.objects.filter(conversation=conversation)
        .select_related("author", "outbound")
        .prefetch_related("attachments")
    )
    if after_id:
        return list(qs.filter(id__gt=after_id).order_by("occurred_at", "id")[:limit])
    if before_id:
        pivot = (
            Interaction.objects.filter(pk=before_id).values_list("occurred_at", flat=True).first()
        )
        if pivot is not None:
            qs = qs.filter(occurred_at__lt=pivot)
    newest = list(qs.order_by("-occurred_at", "-id")[:limit])
    return list(reversed(newest))


def mark_read(conversation: Conversation, user: Any, at: dt.datetime | None = None) -> None:
    """Mark the conversation read for this user and clear its new-message notification."""
    from core.models import Notification
    from messaging.models import ConversationRead

    at = at or timezone.now()
    row, created = ConversationRead.objects.get_or_create(
        conversation=conversation, user=user, defaults={"last_read_at": at}
    )
    if not created and row.last_read_at < at:
        row.last_read_at = at
        row.save(update_fields=["last_read_at", "updated_at"])
    Notification.objects.filter(
        user=user, dedupe_key=f"conv:{conversation.pk}:{user.pk}", is_read=False
    ).update(is_read=True)


def _check_access(conversation: Conversation, user: Any) -> None:
    if not user.has_perm("messaging.add_interaction"):
        raise DomainError("FORBIDDEN", "You cannot reply to conversations.", 403)
    if not Conversation.objects.visible_to(user).filter(pk=conversation.pk).exists():
        raise DomainError("NOT_FOUND", "Conversation not found.", 404)


def _template_context(
    template_key: str, customer: Any, params: list[str] | dict[str, Any] | None
) -> dict[str, Any]:
    from company.constants import ALLOWED_PLACEHOLDERS
    from company.models import MessageTemplate, placeholders_in

    context: dict[str, Any] = {"customer_name": customer.name if customer else ""}
    if isinstance(params, dict):
        context.update(params)
        return context
    template = MessageTemplate.objects.filter(
        key=template_key, channel=TemplateChannel.WHATSAPP, is_active=True
    ).first()
    if template is not None and params:
        import string

        order = [n for _l, n, _s, _c in string.Formatter().parse(template.body) if n]
        allowed = ALLOWED_PLACEHOLDERS.get(template_key, frozenset())
        for name, value in zip(
            [n for n in order if n in allowed and n != "company"], params, strict=False
        ):
            context[name] = value
        _ = placeholders_in
    return context


def reply_in_conversation(
    conversation: Conversation,
    by_user: Any,
    *,
    text: str = "",
    file: Any = None,
    template_key: str | None = None,
    template_params: list[str] | dict[str, Any] | None = None,
) -> Interaction:
    """Staff reply on the same WhatsApp/Messenger thread (contracts/providers.md Reply rules)."""
    from core.validators import FileTypeValidator, sniff_content_type, read_head
    from customers.services import is_withdrawn
    from django.core.exceptions import ValidationError

    from crm.services import mark_first_response, take_conversation
    from messaging.constants import DeliveryStatus, MessageType
    from messaging.models import MessageAttachment

    _check_access(conversation, by_user)
    channel = conversation.channel_account.channel
    text = (text or "").strip()
    if conversation_owner(conversation) is None:
        take_conversation(conversation, by_user)
    now = timezone.now()
    is_open = window_open(conversation_last_inbound(conversation), now)
    rendered = None
    message_type = MessageType.TEXT
    if template_key:
        if channel == Channel.MESSENGER:
            raise DomainError("TEMPLATE_UNSUPPORTED", "Messenger has no message templates.", 409)
        if conversation.customer is not None and is_withdrawn(
            conversation.customer, TemplateChannel.WHATSAPP
        ):
            raise DomainError(
                "CONSENT_WITHDRAWN", "The customer sent STOP; templates cannot be sent.", 409
            )
        context = _template_context(template_key, conversation.customer, template_params)
        rendered = render_template(template_key, TemplateChannel.WHATSAPP, context)
        if not rendered.whatsapp_template_name:
            raise DomainError(
                "TEMPLATE_UNSUPPORTED", "This template has no approved WhatsApp name.", 409
            )
        body = rendered.body
        message_type = MessageType.TEMPLATE
    else:
        if not text and file is None:
            raise DomainError("EMPTY_REPLY", "Type a message or attach a file.")
        if not is_open:
            message = (
                "The 24-hour reply window has closed. Send an approved WhatsApp template."
                if channel == Channel.WHATSAPP
                else "The 24-hour reply window has closed. Call the customer or send a WhatsApp template."
            )
            raise DomainError("REPLY_WINDOW_CLOSED", message, 409)
        body = text
        if file is not None:
            try:
                FileTypeValidator(max_mb=16)(file)
            except ValidationError as err:
                raise DomainError("FILE_INVALID", " ".join(err.messages)) from err
            content_type = sniff_content_type(read_head(file)) or ""
            message_type = (
                MessageType.IMAGE if content_type.startswith("image/") else MessageType.DOCUMENT
            )
    with transaction.atomic():
        lead = conversation_lead(conversation)
        interaction = Interaction.objects.create(
            customer=conversation.customer,
            lead=lead,
            conversation=conversation,
            channel=channel,
            direction=Direction.OUTBOUND,
            message_type=message_type,
            author=by_user,
            body=body,
            delivery_status=DeliveryStatus.QUEUED,
            occurred_at=now,
        )
        if file is not None:
            from messaging.constants import AttachmentKind, DownloadStatus

            MessageAttachment.objects.create(
                interaction=interaction,
                kind=(
                    AttachmentKind.IMAGE
                    if message_type == MessageType.IMAGE
                    else AttachmentKind.DOCUMENT
                ),
                file=file,
                original_name=getattr(file, "name", "file")[:255],
                mime_type=sniff_content_type(read_head(file)) or "",
                size_bytes=getattr(file, "size", None),
                download_status=DownloadStatus.DONE,
            )
        outbound = OutboundMessage.objects.create(
            customer=conversation.customer,
            interaction=interaction,
            template=rendered.template if rendered else None,
            template_params=rendered.params if rendered else [],
            channel=channel,
            rendered_body=body,
        )
        mark_first_response(lead)
        _queue(outbound)
    return interaction


def retry_reply(interaction: Interaction, by_user: Any) -> Interaction:
    """Re-queue a FAILED reply (same row; attempts continue)."""
    from messaging.constants import DeliveryStatus

    conversation = interaction.conversation
    if conversation is None:
        raise DomainError("NOT_FAILED", "Only failed replies can be retried.", 409)
    _check_access(conversation, by_user)
    outbound = getattr(interaction, "outbound", None)
    if outbound is None or interaction.delivery_status != DeliveryStatus.FAILED:
        raise DomainError("NOT_FAILED", "Only failed replies can be retried.", 409)
    if not outbound.template_id and not window_open(conversation_last_inbound(conversation)):
        raise DomainError("REPLY_WINDOW_CLOSED", "The 24-hour reply window has closed.", 409)
    with transaction.atomic():
        outbound.status = OutboundStatus.QUEUED
        outbound.last_error = ""
        outbound.save(update_fields=["status", "last_error", "updated_at"])
        interaction.delivery_status = DeliveryStatus.QUEUED
        interaction.save(update_fields=["delivery_status", "updated_at"])
        _queue(outbound)
    return interaction


def add_note(conversation: Conversation, by_user: Any, text: str) -> Interaction:
    """Internal note inside a conversation; never sent (FR-019h)."""
    _check_access(conversation, by_user)
    text = (text or "").strip()
    if not text:
        raise DomainError("EMPTY_REPLY", "Type a note.")
    return Interaction.objects.create(
        customer=conversation.customer,
        lead=conversation_lead(conversation),
        conversation=conversation,
        channel=InteractionChannel.NOTE,
        direction=Direction.INTERNAL,
        author=by_user,
        body=text,
        occurred_at=timezone.now(),
    )


def refuse_channel_message_change(interaction: Interaction) -> None:
    """Staff can never edit or delete a WhatsApp/Messenger message (FR-019h)."""
    if interaction.is_channel_message:
        raise DomainError("MESSAGE_LOCKED", "Channel messages cannot be edited or deleted.", 409)


def apply_delivery_status(update: Any) -> int:
    """Move outbound delivery statuses forward only; failures notify the sender (webhooks.md)."""
    from messaging.constants import DELIVERY_RANK, DeliveryStatus

    status = update.status
    if update.provider_message_id:
        targets = list(
            Interaction.objects.filter(
                provider_message_id=update.provider_message_id,
                conversation__channel_account_id=update.channel_account_id,
                direction=Direction.OUTBOUND,
            ).select_related("author", "customer")
        )
    elif update.contact_id and update.watermark is not None:
        targets = list(
            Interaction.objects.filter(
                conversation__channel_account_id=update.channel_account_id,
                conversation__contact_external_id=update.contact_id,
                direction=Direction.OUTBOUND,
                occurred_at__lte=update.watermark,
            ).exclude(delivery_status__in=[DeliveryStatus.FAILED, DeliveryStatus.QUEUED, ""])
        )
    else:
        return 0
    changed = 0
    for interaction in targets:
        if status == DeliveryStatus.FAILED:
            if interaction.delivery_status == DeliveryStatus.FAILED:
                continue
            interaction.delivery_status = DeliveryStatus.FAILED
            interaction.save(update_fields=["delivery_status", "updated_at"])
            outbound = getattr(interaction, "outbound", None)
            error = (
                " ".join(x for x in [update.error_code or "", update.error_title or ""] if x)
                or "Failed"
            )
            if outbound is not None:
                outbound.status = OutboundStatus.FAILED
                outbound.last_error = error
                outbound.save(update_fields=["status", "last_error", "updated_at"])
            notify(
                interaction.author
                or (interaction.customer.owner if interaction.customer else None),
                NotificationKind.MESSAGE_FAILED,
                f"Reply to {interaction.customer} failed: {error}",
                f"/inbox/{interaction.conversation_id}/",
                dedupe_key=f"reply-failed:{interaction.pk}",
            )
            changed += 1
            continue
        ranks: dict[str, int] = {str(k): v for k, v in DELIVERY_RANK.items()}
        current = ranks.get(interaction.delivery_status, -1)
        if ranks.get(status, -1) > current:
            interaction.delivery_status = status
            interaction.save(update_fields=["delivery_status", "updated_at"])
            changed += 1
    return changed


def apply_inbound_change(msg: Any) -> Interaction | None:
    """ECHO (sent outside the system), EDIT and DELETE events (webhooks.md)."""
    from messaging.constants import DeliveryStatus, EventKind
    from messaging.models import ChannelAccount

    account = ChannelAccount.objects.get(pk=msg.channel_account_id)
    if msg.kind == EventKind.ECHO:
        if Interaction.objects.filter(
            provider_message_id=msg.provider_message_id, conversation__channel_account=account
        ).exists():
            return None
        conversation = get_or_create_conversation(account, msg.sender_id, msg.sender_name)
        body = msg.text or ""
        return Interaction.objects.create(
            customer=conversation.customer,
            lead=conversation_lead(conversation),
            conversation=conversation,
            channel=account.channel,
            direction=Direction.OUTBOUND,
            message_type=msg.message_type or "TEXT",
            author=None,
            body=f"{body}\n(Sent outside the system)".strip(),
            provider_message_id=msg.provider_message_id,
            delivery_status=DeliveryStatus.SENT,
            occurred_at=msg.sent_at,
        )
    interaction = Interaction.objects.filter(
        provider_message_id=msg.provider_message_id, conversation__channel_account=account
    ).first()
    if interaction is None:
        return None
    if msg.kind == EventKind.EDIT:
        interaction.edited_at = msg.sent_at
        interaction.body = f"{interaction.body}\nEdited: {msg.text}"
        interaction.save(update_fields=["edited_at", "body", "updated_at"])
    elif msg.kind == EventKind.DELETE:
        interaction.deleted_by_customer_at = msg.sent_at
        interaction.save(update_fields=["deleted_by_customer_at", "updated_at"])
    return interaction


PRESENCE_SECONDS = 30


def set_presence(conversation: Conversation, user: Any, typing: bool) -> None:
    """Remember for 30 s that `user` is viewing (or typing in) the conversation (cache only)."""
    from django.core.cache import cache

    key = f"presence:{conversation.pk}"
    now = timezone.now().timestamp()
    rows: dict[str, Any] = {k: v for k, v in (cache.get(key) or {}).items() if v["until"] > now}
    rows[str(user.pk)] = {
        "name": user.get_short_name(),
        "typing": bool(typing),
        "until": now + PRESENCE_SECONDS,
    }
    cache.set(key, rows, PRESENCE_SECONDS)


def presence(conversation: Conversation, exclude: Any = None) -> list[dict[str, Any]]:
    """Other users viewing or typing in the conversation right now."""
    from django.core.cache import cache

    now = timezone.now().timestamp()
    rows = cache.get(f"presence:{conversation.pk}") or {}
    skip = str(exclude.pk) if exclude is not None else None
    return [
        {"name": v["name"], "typing": v["typing"]}
        for k, v in rows.items()
        if v["until"] > now and k != skip
    ]


def dashboard_counts(user: Any, today: dt.date) -> list[dict[str, Any]]:
    """Home-page card."""
    return [
        {
            "key": "unread_messages",
            "label": gettext_lazy("Unread messages"),
            "value": unread_total(user),
            "url": f"{reverse('messaging:inbox')}?unread=1",
        }
    ]


def reply(customer: Any, channel: str, text: str, by_user: Any) -> Interaction:
    """Timeline shortcut: reply on the customer's conversation for `channel` (same rules as the inbox)."""
    conversation = (
        Conversation.objects.filter(customer=customer, channel_account__channel=channel)
        .select_related("channel_account")
        .first()
    )
    if conversation is None:
        raise DomainError(
            "NO_CONVERSATION", "This customer has no conversation on that channel yet.", 409
        )
    return reply_in_conversation(conversation, by_user, text=text)


def save_attachment_to_vault(attachment: Any, doc_type: str, traveller: Any, by_user: Any) -> Any:
    """'Save to documents': copy a chat file into the customer's vault once (FR-019g)."""
    from customers.services import add_document
    from messaging.models import MessageAttachment

    with transaction.atomic():
        locked = (
            MessageAttachment.objects.select_for_update(of=("self",))
            .select_related("interaction__conversation")
            .get(pk=attachment.pk)
        )
        if locked.saved_document_id:
            raise DomainError("ALREADY_SAVED", "This file is already in the documents.", 409)
        conversation = locked.interaction.conversation
        if conversation is None or conversation.customer_id is None or not locked.file:
            raise DomainError("NOT_SAVABLE", "This file cannot be saved.", 409)
        if not by_user.has_perm("customers.add_customerdocument"):
            raise DomainError("FORBIDDEN", "You cannot add documents.", 403)
        with locked.file.open("rb") as handle:
            from django.core.files.base import ContentFile

            content = ContentFile(handle.read(), name=locked.original_name or "document")
        customer = conversation.customer
        assert customer is not None
        document = add_document(customer, content, doc_type, traveller=traveller, by_user=by_user)
        locked.saved_document = document
        locked.save(update_fields=["saved_document", "updated_at"])
    return document


def share_document(
    customer: Any, document: Any, channels: list[str], by_user: Any
) -> list[OutboundMessage]:
    """Send a signed link to an invoice, receipt, refund note or voucher (an operations case).

    WhatsApp uses its approved template outside the 24-hour window; SMS and email as written.
    """
    from company.constants import TemplateKey
    from company.models import MessageTemplate
    from core.money import format_bdt
    from operations.models import ServiceCase
    from sales.models import CustomerRefundPayout, Invoice, Payment
    from sales.services import share_link

    from operations.services import voucher_context, voucher_link

    context: dict[str, Any]
    if isinstance(document, ServiceCase):  # a voucher; its link is signed by operations
        link = voucher_link(document)
        key, label = TemplateKey.DOCUMENT_READY, str(voucher_context(document)["title"]).lower()
        context = {"number": document.number}
    elif isinstance(document, Invoice):
        key, label = TemplateKey.INVOICE, "invoice"
        totals = document.totals
        context = {
            "number": document.number,
            "total": format_bdt(totals.total),
            "balance": format_bdt(totals.balance_due),
        }
    elif isinstance(document, Payment):
        key, label = TemplateKey.RECEIPT, "receipt"
        context = {"number": document.number, "amount": format_bdt(document.amount)}
    elif isinstance(document, CustomerRefundPayout):
        key, label = TemplateKey.REFUND_NOTE, "refund note"
        context = {"number": document.number, "amount": format_bdt(document.amount)}
    else:  # pragma: no cover
        raise DomainError("NOT_SHAREABLE", "This document cannot be shared.")
    if not isinstance(document, ServiceCase):
        link = share_link(document)
    context.update(
        {"customer_name": customer.name, "link": link, "document": f"{label} {context['number']}"}
    )
    sent = []
    for channel in channels:
        template_key = key
        if (
            channel == Channel.WHATSAPP
            and not MessageTemplate.objects.filter(
                key=key, channel=TemplateChannel.WHATSAPP, is_active=True
            )
            .exclude(whatsapp_template_name="")
            .exists()
        ):
            template_key = TemplateKey.DOCUMENT_READY
        try:
            sent.append(
                send_to_customer(
                    customer,
                    template_key,
                    context,
                    document,
                    purpose=Purpose.TRANSACTIONAL,
                    channel=channel,
                )
            )
        except DomainError:
            continue
    return sent


def requeue_stuck_inbound_events(older_than_minutes: int = 2) -> int:
    """Send PENDING inbound events older than `older_than_minutes` back to the worker (research R7)."""
    from messaging.constants import EventKind, EventStatus
    from messaging.models import InboundEvent
    from messaging.tasks import process_inbound_event, process_status_event

    cutoff = timezone.now() - dt.timedelta(minutes=older_than_minutes)
    count = 0
    for event in InboundEvent.objects.filter(
        status=EventStatus.PENDING, received_at__lt=cutoff
    ).order_by("received_at")[:500]:
        task = process_status_event if event.kind == EventKind.STATUS else process_inbound_event
        task.delay(event.pk)
        count += 1
    return count
