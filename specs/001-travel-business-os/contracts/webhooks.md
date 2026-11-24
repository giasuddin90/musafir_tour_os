# Contract: Inbound Webhooks (Release 1)

Musafir receives messages from Meta for **WhatsApp Business (Cloud API)** and **Facebook Messenger**. Both use
the same verification and signature scheme. Webhook views are CSRF-exempt (signature replaces CSRF) and do
no business work: they verify, store, enqueue and return.

## Endpoints

| Method | Path | Channel |
|---|---|---|
| GET, POST | `/webhooks/whatsapp/<channel_account_id>/` | WhatsApp Cloud API |
| GET, POST | `/webhooks/messenger/<channel_account_id>/` | Messenger Platform |

`channel_account_id` selects the `ChannelAccount`, whose verify token and app secret are read from env
vars named by its `env_prefix`, so several
numbers or pages can be connected.

## Verification handshake — GET

Query: `hub.mode=subscribe`, `hub.verify_token=<token>`, `hub.challenge=<string>`.

- token matches the account's verify token → `200 text/plain` body = `hub.challenge`
- otherwise → `403`

## Event delivery — POST

Headers: `X-Hub-Signature-256: sha256=<hex HMAC-SHA256 of raw body using app secret>`.

1. Compute HMAC over the **raw** request body; compare in constant time. Mismatch/missing → `403`, nothing stored.
2. Parse JSON; for each item insert an `InboundEvent` with its `kind` and a unique `provider_event_id`
   (duplicate → skipped, so Meta retries are idempotent):

   | Channel | Payload path | `kind` | `provider_event_id` |
   |---|---|---|---|
   | WhatsApp | `entry[].changes[].value.messages[]` | MESSAGE | `messages[].id` |
   | WhatsApp | `entry[].changes[].value.statuses[]` (sent / delivered / read / failed + `errors[]`) | STATUS | `<id>:<status>` |
   | Messenger | `entry[].messaging[].message` (not echo) | MESSAGE | `message.mid` |
   | Messenger | `entry[].messaging[].message` with `is_echo: true` | ECHO | `message.mid` |
   | Messenger | `entry[].messaging[].delivery` / `.read` (watermark) | STATUS | `<psid>:<delivery\|read>:<watermark>` |
   | Messenger | `entry[].messaging[].message_edit` | EDIT | `<mid>:edit:<num_edit>` |
   | either | an unsend/delete notice, where the channel sends one | DELETE | `<id>:delete` |

3. Enqueue `messaging.process_inbound_event` (MESSAGE, ECHO, EDIT, DELETE) or
   `messaging.process_status_event` (STATUS) for each new event.
4. Return `200` within 1 s, even if processing later fails (failures are visible in the event list and
   retried; Meta must not keep re-sending).

## Status processing (`messaging.services.apply_delivery_status`)

- WhatsApp: find the `Interaction` by `provider_message_id`; move `delivery_status` **forward only**
  (QUEUED → SENT → DELIVERED → READ); `failed` sets FAILED and copies the error title/code to
  `OutboundMessage.last_error`, then notifies the sender (FR-019c).
- Messenger: `delivery`/`read` carry a watermark time; every OUTBOUND interaction in that conversation with
  `occurred_at ≤ watermark` moves forward to DELIVERED/READ.
- A status for an unknown message id (sent before the system existed) is marked PROCESSED and ignored.

## Normalised message (output of each channel's parser)

```text
InboundMessage
  channel            WHATSAPP | MESSENGER
  channel_account_id int
  kind               MESSAGE | ECHO | EDIT | DELETE
  provider_message_id str
  sender_id          WhatsApp: wa_id (phone digits)   Messenger: page-scoped id (PSID)
                     (for ECHO: the recipient's PSID — the contact)
  sender_phone       E.164 or None (Messenger: None)
  sender_name        profile name if provided
  message_type       TEXT | IMAGE | DOCUMENT | AUDIO | VIDEO | STICKER | LOCATION | CONTACT | REACTION | UNSUPPORTED
  text               str ('' for media-only; a label such as "Location shared" for types the system cannot show)
  attachments        list[{kind, provider_media_id or url, mime_type, filename, caption}]
  reply_to_id        provider id of the quoted message, or None
  sent_at            aware datetime from the provider timestamp (Asia/Dhaka for display)

DeliveryStatus
  channel, channel_account_id
  provider_message_id str | None      # WhatsApp
  contact_id          str | None      # Messenger PSID (watermark statuses)
  status              SENT | DELIVERED | READ | FAILED
  watermark           aware datetime | None   # Messenger
  error_code, error_title  str | None
  at                  aware datetime
```

## Processing rules (`crm.services.ingest_inbound_message`) — kind MESSAGE

1. Get or create the `Conversation` for (`channel_account`, `sender_id`) under `select_for_update()`.
2. Match customer by `sender_phone` (normalised) or by `whatsapp_id` / `messenger_psid`; create a customer
   (owner = assigned salesperson, or null = unassigned when no rule gives one; source channel recorded) if
   none; link the conversation to it.
3. If the text is a stop keyword (`STOP`, `UNSUBSCRIBE`, case-insensitive), record `Consent(WITHDRAWN, STOP_KEYWORD)` for
   that channel, store the message in the conversation, and do not create a lead.
4. Find the customer's open lead for the inferred service (or any open lead if service unknown); if none,
   create a lead with `source` = channel and run assignment rules (owner may stay null — research R25).
5. Append `Interaction(INBOUND, conversation, lead, message_type, occurred_at = sent_at)` — skipped if the
   same `provider_message_id` is already in the conversation; create one `MessageAttachment(PENDING)` per
   attachment and enqueue `download_message_media` (the file goes to `media/messages/`, **not** the vault).
6. Notify the conversation owner (or, when unassigned, users with `view_unassigned_conversation`) once per
   unread conversation (`dedupe_key = "conv:<id>:<user>"`); the 24-hour reply window restarts at `sent_at`.

Other kinds (`messaging.services.apply_inbound_change`):

- **ECHO** (Messenger reply typed in Meta Business Suite): append `Interaction(OUTBOUND, author = null,
  delivery_status = SENT)` labelled "Sent outside the system" — unless an outbound interaction already has
  that `provider_message_id` (it was sent from the dashboard).
- **EDIT**: set `edited_at` and append the new text as "Edited: …" to the body; the original text is kept.
- **DELETE**: set `deleted_by_customer_at`; the stored body stays and is shown as "Deleted by customer".

Media downloads (`fetch_media`) and outbound sends use the account's access token through the provider classes in
[providers.md](providers.md). Tests use recorded payload fixtures with locally computed signatures.
