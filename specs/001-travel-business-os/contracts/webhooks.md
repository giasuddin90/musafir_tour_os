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
2. Parse JSON; for each message/event inside `entry[].changes[].value.messages[]` (WhatsApp) or
   `entry[].messaging[]` (Messenger), insert an `InboundEvent` keyed by the provider message id
   (`messages[].id` / `message.mid`). Duplicate id → skipped (Meta retries are idempotent).
3. Enqueue `messaging.process_inbound_event` for each new event.
4. Return `200` within 1 s, even if processing later fails (failures are visible in the event list and
   retried; Meta must not keep re-sending).
5. Status callbacks (WhatsApp `statuses[]`: sent/delivered/read/failed) update `Interaction.delivery_status` /
   `OutboundMessage.status` by provider message id.

## Normalised message (output of each channel's parser)

```text
InboundMessage
  channel            WHATSAPP | MESSENGER
  channel_account_id int
  provider_message_id str
  sender_id          WhatsApp: wa_id (phone digits)   Messenger: page-scoped id (PSID)
  sender_phone       E.164 or None (Messenger: None)
  sender_name        profile name if provided
  text               str ('' for media-only)
  attachments        list[{type, provider_media_id, mime_type}]
  sent_at            aware datetime (Asia/Dhaka for display)
```

## Processing rules (`crm.services.ingest_inbound_message`)

1. Match customer by `sender_phone` (normalised) or by `whatsapp_id` / `messenger_psid`; create a customer
   (owner = assigned salesperson, source channel recorded) if none.
2. If the text is a stop keyword (`STOP`, `UNSUBSCRIBE`, case-insensitive), record `Consent(WITHDRAWN, STOP_KEYWORD)` for
   that channel and do not create a lead.
3. Find the customer's open lead for the inferred service (or any open lead if service unknown); if none,
   create a lead with `source` = channel and run assignment rules.
4. Append an `Interaction(INBOUND)`; download media into the customer's documents asynchronously.
5. Notify the lead owner; the 24-hour reply window for that customer/channel restarts at `sent_at`.

Media downloads and outbound sends use the account's access token through the provider classes in
[providers.md](providers.md). Tests use recorded payload fixtures with locally computed signatures.
