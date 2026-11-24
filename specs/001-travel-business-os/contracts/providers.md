# Contract: Provider Interfaces (Release 1)

Constitution II: each kind of outside service has **one abstract interface** and **one class per provider**,
called **only from service functions**. Concrete classes are chosen by settings/env, so tests and development
use console/fake providers and never call real services.

Location: `messaging/providers/`.

## InboundChannel

```text
class InboundChannel(ABC):
    channel: str                                   # "WHATSAPP", "MESSENGER", later "WEBSITE", "EMAIL", …
    def verify_handshake(request, account) -> HttpResponse | None
    def verify_signature(raw_body: bytes, headers, account) -> bool
    def parse(payload: dict, account) -> list[InboundMessage]      # see webhooks.md
    def parse_statuses(payload: dict, account) -> list[DeliveryStatus]   # see webhooks.md
```

Registered in settings: `MESSAGING_INBOUND_CHANNELS = {"WHATSAPP": "…whatsapp_cloud.WhatsAppCloudChannel",
"MESSENGER": "…messenger.MessengerChannel"}`. Adding a channel = new class + one settings line (FR-015a).

## OutboundChannel

```text
class OutboundChannel(ABC):
    channel: str
    def can_send_free_form(customer, now) -> bool            # inside the 24-hour window?
    def send_text(account, recipient_id: str, text: str) -> SendResult
    def send_template(account, recipient_id: str, template_name: str,
                      params: list[str]) -> SendResult        # English templates only
    def send_media(account, recipient_id: str, kind: "IMAGE" | "DOCUMENT", file: File,
                   filename: str, caption: str = "") -> SendResult   # uploads the file, then sends it
    def fetch_media(account, provider_media_id: str) -> MediaFile     # bytes + mime type + filename
    def window_ends_at(last_inbound_at: datetime | None) -> datetime | None   # last inbound + 24 h

SendResult = {ok: bool, provider_message_id: str | None, error_code: str | None,
              retryable: bool}
```

Implementations: `WhatsAppCloudChannel`, `MessengerChannel` (`send_template` → not supported →
`SendResult(ok=False, error_code="TEMPLATE_UNSUPPORTED", retryable=False)`), `ConsoleChannel` (dev/test).

## SmsProvider

```text
class SmsProvider(ABC):
    def send(to_e164: str, text: str) -> SendResult
```

Implementations: `ConsoleSmsProvider` (dev/test, logs a masked number), one HTTP adapter for the gateway
Musafir contracts (selected by `SMS_PROVIDER` env; credentials from env). Used only as the
fallback for automated WhatsApp messages.

## Email

Django's email backend (`EMAIL_BACKEND` env: SMTP in production, console in development). Wrapped by
`messaging.services.send_email(customer, template_key, context)` for consistency with the other channels.

## Sending rules (`messaging.services.send_to_customer`)

1. No `Consent(GRANTED)` for the channel and the message is promotional/greeting → record
   `OutboundMessage(SKIPPED_NO_CONSENT)`; stop. (Receipts the customer asked for are allowed.)
2. Choose channel: WhatsApp → SMS fallback (automated messages never use Messenger outside 24 h).
3. Inside 24-hour window → free-form text allowed; outside → `send_template` with the `MessageTemplate`'s
   `whatsapp_template_name`; if no approved template → `SKIPPED_OUTSIDE_WINDOW`, then SMS fallback.
4. Send through Celery task `send_outbound_message`; retry `retryable` errors up to 5 times with exponential
   back-off; final failure logs on the customer timeline and notifies the owner (spec edge case).
5. Never put passport/NID numbers in outbound text or logs.

## Reply rules (`messaging.services.reply_in_conversation`) — FR-019c, FR-019d

Staff replies from the Conversations inbox (or the lead/customer timeline, which uses the same function):

1. The user must see the conversation (`visible_to(user)`) and have `messaging.add_interaction`; an
   unassigned conversation is taken by the replying user first (lead and customer owner set, audited).
2. Free text, image or file: allowed only while `window_open`; otherwise `REPLY_WINDOW_CLOSED` (409). On
   WhatsApp the reply box then lists the active `MessageTemplate`s that have a `whatsapp_template_name`; on
   Messenger it explains the window is closed and suggests a call or a WhatsApp template.
3. Template: allowed at any time on WhatsApp; `TEMPLATE_UNSUPPORTED` on Messenger.
4. Consent is **not** required for a reply inside the window (it answers the customer's own message, FR-008
   covers marketing and greetings only); a WhatsApp template sent outside the window by staff is
   transactional and is allowed unless the customer sent STOP (consent WITHDRAWN → `CONSENT_WITHDRAWN`).
5. In one transaction: create `Interaction(OUTBOUND, author=user, delivery_status=QUEUED, occurred_at=now)`
   with its `MessageAttachment` (outbound files ≤ 16 MB, PDF/JPEG/PNG, validated like vault uploads) and an
   `OutboundMessage(interaction=…)`; on commit enqueue `send_outbound_message`.
6. The task calls `send_text` / `send_media` / `send_template`; on success stores `provider_message_id` and
   sets SENT; `retryable` errors retry ×5 with back-off; final failure sets FAILED with `last_error` and
   notifies the author. `retry_reply(interaction, by_user)` re-queues a FAILED reply (same row, attempts
   continue) if the window still allows it.
7. Sending a reply counts as the lead's first response (`first_response_at`, research R10).
8. Never put passport/NID numbers in outbound text or logs.
