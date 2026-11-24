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
    def parse_statuses(payload: dict, account) -> list[DeliveryStatus]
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
    def fetch_media(account, provider_media_id: str) -> bytes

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
