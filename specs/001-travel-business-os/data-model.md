# Data Model: Musafir Travel Business OS — Release 1

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions (Constitution V and VIII). The schema MUST run unchanged on SQLite and PostgreSQL 16.

- Every model inherits `core.TimeStampedModel` (`created_at` indexed, `updated_at`), directly or through
  `SoftDeleteModel` (`deleted_at`, `deleted_by`; default manager hides deleted rows, `all_objects` shows them)
  and/or `UUIDModel` (UUID primary key).
- **UUID** = externally visible (appears in URLs or shared links). **SD** = soft-deleted. **A** = audited
  (`AuditedModel` mixin writes field diffs).
- Money: `Decimal(12,2)`, BDT only. Rounding (`ROUND_HALF_UP`) happens only in Python, when an amount is first
  stored; derived totals are sums and differences of stored 2-decimal amounts, so SQL never rounds.
- **3NF**: nothing that can be looked up or worked out is stored. Totals, balances, statuses that follow from
  other rows, overdue flags and unallocated amounts are **derived** by queryset annotations (for lists and
  filters) and model properties (for one object) — marked *derived* below. A stored copy is allowed only as a
  **snapshot** that must not change later (VAT rate at confirmation, charged VAT and approved refund amounts, prices on a
  line) and the field carries a comment saying so — marked *snapshot* below.
- **Relations** are real `ForeignKey`/`OneToOneField`/`ManyToManyField`s, each with a `related_name`
  (plural of the child, or role-based when a model has several FKs to the same target, e.g.
  `confirmed_invoices`). The two generic relations (audit target, outbound context) are
  justified in [plan.md](plan.md) Complexity Tracking.
- **`on_delete`** (unless a field says otherwise): `CASCADE` for child rows that mean nothing without their
  parent (invoice → lines, instalments; payment → allocations; role → module scopes;
  lead → stage changes; user → staff profile, notifications; interaction → message attachments; conversation →
  read markers); `PROTECT` for every link to a business or money
  record (customer, traveller, vendor, invoice, invoice line, payment, refund, money account, expense category,
  expense, branch, user, role, service item, message template) and for every FK on an audit row; `SET_NULL` (with
  `null=True`) only for optional links to non-money records (e.g. `Lead.customer`, `FollowUp.lead`). Business
  records are soft-deleted, so `PROTECT` only guards against hard deletes.
- **Nulls**: text fields use `blank=True` with `""` — never `null=True` — so "empty" has one meaning (matching
  and lookups ignore `""`). `null=True` is used only where "unknown" is a real state (dates, numbers, optional
  FKs).
- **Constraints** live in the database, named `<app>_<model>_<rule>`: every "unique" below is a `unique=True`
  or `UniqueConstraint` (with `condition=` where noted, e.g. ignoring `""` or soft-deleted rows), and every
  numeric or cross-field rule (`> 0`, `≥ 0`, `due_date ≥ issue_date`, `discount ≤ quantity × unit_price`,
  "one of lead/customer") is a `CheckConstraint`.
- **Indexes** only where queried: FKs are indexed already; extra indexes are listed below (filters, ordering,
  search, alerts). No index is added without a query that uses it.
- **Concurrency**: number sequences, round-robin pointers and balances are changed under `select_for_update()`
  or with `F()` expressions inside `transaction.atomic()` (on SQLite the whole write is serialised, which gives
  the same result).
- **Migrations**: schema and data migrations are separate files; data migrations (seeds excluded) have a
  reverse function.
- `owner` + `branch` on business records drive the data-level filter `visible_to(user)` (research R3).
- Choices live in each app's `constants.py` as `TextChoices`.

---

## core

### DocumentSequence
| Field | Type | Rules |
|---|---|---|
| doc_type | choice: INVOICE, RECEIPT, REFUND_NOTE, VENDOR_PAYMENT, EXPENSE | |
| branch | FK company.Branch | |
| year | int | |
| last_number | int ≥ 0 | locked with `select_for_update` when issuing |

Unique (`doc_type`, `branch`, `year`). Number format `{PREFIX}-{BRANCH_CODE}-{YEAR}-{00000}`.

### Notification
| Field | Type | Rules |
|---|---|---|
| user | FK users.User | recipient |
| kind | FOLLOW_UP_DUE, FOLLOW_UP_OVERDUE, LEAD_ASSIGNED, LEAD_REASSIGNED, UNASSIGNED_LEAD, NEW_MESSAGE, PASSPORT_EXPIRY, INVOICE_OVERDUE, REFUND_AWAITING_APPROVAL, VENDOR_DUE, VENDOR_COST_MISSING, MESSAGE_FAILED | |
| text | str(255) | plain English |
| url | str | link to the record |
| is_read | bool, indexed | |
| dedupe_key | str, blank | `UniqueConstraint(user, dedupe_key, condition: is_read = false and dedupe_key ≠ "")` — the same alert is not repeated |

Served by `/api/notifications/` ([contracts/ajax.md](contracts/ajax.md)).

---

## users

### User (custom `AUTH_USER_MODEL`, A)
| Field | Type | Rules |
|---|---|---|
| email | email, unique | sign-in identifier |
| full_name | str(150) | |
| mobile | str (E.164), blank | contact only |
| password | Django hashed password | set by the user or reset by the super admin; never logged or audited |
| role | FK Role | required for staff; investors arrive in P3 |
| is_active | bool | deactivation blocked while user owns open leads/follow-ups (spec edge case) |

### Role (A)
| Field | Type | Rules |
|---|---|---|
| name | str, unique | seeded: the nine spec roles |
| group | OneToOne auth.Group | holds Module → Action permissions |
| discount_limit_percent | Decimal(5,2) | max line discount without `approve_discount` |
| is_system | bool | seeded roles cannot be deleted |

### RoleModuleScope
| Field | Type | Rules |
|---|---|---|
| role | FK Role | |
| module | choice: CRM, CUSTOMERS, SALES, VENDORS, FINANCE, SETTINGS, USERS, AUDIT (later: OPERATIONS, HR, …) | |
| data_level | choice: OWN, TEAM, BRANCH, COMPANY | |

Unique (`role`, `module`).

### StaffProfile (A)
| Field | Type | Rules |
|---|---|---|
| user | OneToOne User | |
| branch | FK company.Branch | |
| reports_to | FK User, null | no cycles (validated) — defines TEAM |
| designation | str | extended by HR in P3 |

---

## company

### CompanyProfile (singleton, A)
| Field | Type | Rules |
|---|---|---|
| name | str(150) | printed on every document |
| logo | image, blank | PNG/JPEG ≤ 2 MB; printed on documents |
| trade_licence_no, iata_code, atab_no | str, blank | printed on documents |
| address | text | head-office address; printed when a branch has none |
| phone | str (E.164) | |
| email | email | |
| website | URL, blank | |

### Branch (A, SD)
| Field | Type | Rules |
|---|---|---|
| name, code | str; code unique, 2–5 upper-case letters | code used in document numbers |
| address, phone, email | | printed on documents |
| working_hours | JSON {weekday: [start, end]} | pauses lead SLA outside hours |
| is_active | bool | |

### CompanySettings (singleton, A)
| Field | Type | Default |
|---|---|---|
| vat_enabled | bool | false |
| vat_rate | Decimal(5,2) 0–100 | 15.00 |
| lead_response_minutes | int | 30 |
| follow_up_reminder_minutes | int | 30 (before due) |
| passport_warning_months | int | 6 |
| vendor_due_alert_days | int | 3 (before vendor cost due) |

### MessageTemplate (A)
| Field | Type | Rules |
|---|---|---|
| key | choice: INVOICE, RECEIPT, REFUND_NOTE, REISSUE_NOTICE, DOCUMENT_READY, PASSPORT_EXPIRY, BIRTHDAY, ANNIVERSARY, FOLLOW_UP (no payment-due, overdue or travel-date reminder templates — out of scope) | |
| channel | choice: WHATSAPP, SMS, EMAIL | |
| subject | str, blank | email only |
| body | text with `{placeholders}` | placeholders validated against the key's allowed list |
| whatsapp_template_name | str, blank | required for WHATSAPP (Meta-approved template) — `CheckConstraint` |
| is_active | bool | |

Unique (`key`, `channel`). English only.

---

## audit

### AuditEntry (append-only; a DB trigger rejects UPDATE/DELETE on both SQLite and PostgreSQL)
| Field | Type |
|---|---|
| actor | FK User, null (system jobs), `PROTECT` |
| action | CREATE, UPDATE, DELETE, RESTORE, APPROVE, SIGN_IN, SIGN_IN_FAILED, SIGN_OUT, PASSWORD_RESET (by super admin), PASSWORD_CHANGED (by user), EXPORT, MERGE, CONFIRM, REISSUE, REFUND_REQUEST, REFUND_APPROVE, REFUND_REJECT, CANCEL |
| content_type, object_id | generic target (`content_type` FK `PROTECT`; object_id as text for UUID/int); indexed together |
| object_repr | str (masked) |
| changes | JSON `{field: [old, new]}`, sensitive values masked |
| ip_address, user_agent | |
| created_at | indexed |

---

## customers

### Customer (UUID, SD, A)
| Field | Type | Rules |
|---|---|---|
| customer_type | INDIVIDUAL, FAMILY, CORPORATE | |
| name | str | person, family label or company name |
| primary_phone | str E.164, blank | indexed; normalised |
| email | str, blank | lower-cased, indexed |
| messenger_psid | str, blank | page-scoped id for Messenger-only contacts; indexed (matching) |
| whatsapp_id | str, blank | indexed (matching) |
| address, city, country | | |
| date_of_birth, anniversary | date, null | for greetings (individuals) |
| corporate_contact_person, corporate_billing_email | str, blank | corporate only |
| owner | FK User, null, `PROTECT` | data level; null = *unassigned* contact created from an inbound message when no assignment rule gives an owner (research R25); set when a user takes or assigns it |
| branch | FK Branch | |
| merged_into | FK self, null, `PROTECT` | set when merged |
| notes | text | |

### Traveller (SD, A)
| Field | Type | Rules |
|---|---|---|
| customer | FK Customer | a FAMILY/CORPORATE customer has many; an INDIVIDUAL has one (self) |
| full_name (as in passport), gender, date_of_birth | | |
| passport_number | str, blank, indexed | normalised (upper case, no spaces); masked for roles without `view_identity_documents`; not encrypted |
| passport_issue_date, passport_expiry_date | date, null | expiry indexed for alerts |
| nationality | country code | |
| nid_number | str, blank, indexed | normalised; masked like passport; not encrypted |
| relation | SELF, SPOUSE, CHILD, PARENT, EMPLOYEE, OTHER | |

### CustomerDocument (UUID, SD, A)
| Field | Type | Rules |
|---|---|---|
| customer | FK Customer | |
| traveller | FK Traveller, null, `PROTECT` | |
| doc_type | PASSPORT, PHOTO, NID, BANK_STATEMENT, VISA, OTHER | |
| file | normal file in private storage (`media/documents/`, UUID name) | PDF/JPEG/PNG by magic bytes, ≤ 10 MB; not encrypted |
| original_name, content_type, size_bytes | | |
| expiry_date | date, null | indexed (alerts) |
| uploaded_by | FK User | |

### Consent (A)
| Field | Type | Rules |
|---|---|---|
| customer | FK Customer | |
| channel | WHATSAPP, SMS, EMAIL | |
| status | GRANTED, WITHDRAWN | latest row wins |
| source | FORM, VERBAL, INBOUND_MESSAGE, STOP_KEYWORD | |
| recorded_by | FK User, null | |

### DuplicateFlag (A)
customer_a, customer_b (FK Customer), matched_on (PHONE, EMAIL, PASSPORT, NID), status (OPEN, MERGED,
NOT_DUPLICATE), resolved_by, resolved_at.

### CustomerOpeningBalance (UUID, A)
customer (OneToOne), direction (`CUSTOMER_OWES` | `MUSAFIR_OWES`), amount (> 0), as_of_date, note, created_by.
Shown as the first customer-ledger row (research R18). `CUSTOMER_OWES` is collectable through
`PaymentAllocation`; `MUSAFIR_OWES` counts as customer credit (FR-026a). Opening balances are not sales and never
appear on the profit & loss.

---

## crm

### Lead (UUID, SD, A)
| Field | Type | Rules |
|---|---|---|
| customer | FK Customer, null, `SET_NULL` | linked by duplicate matching (R12) |
| contact_name, contact_phone, contact_email | str, blank | captured before a customer exists |
| source | WHATSAPP, MESSENGER, PHONE, WALK_IN, WEBSITE, INSTAGRAM, EMAIL, REFERRAL, OTHER | WHATSAPP/MESSENGER are automatic in R1 |
| referral_by / campaign_tag | str, blank | |
| service | AIR_TICKET, VISA, TOUR, HOTEL, HAJJ_UMRAH, MEDICAL, STUDY, CORPORATE | |
| destination | str, blank | requirement details |
| travel_date, travellers_count, budget | date / positive int / Decimal, null | requirement details (null = not known yet) |
| stage | see state machine | indexed |
| score | HOT, WARM, COLD, blank (= not scored) | |
| score_source | MANUAL (AI later) | |
| owner | FK User, null, `PROTECT` | null = *unassigned* (research R25) — allowed only for automatic sources: `CheckConstraint` `crm_lead_owner_or_auto_source` (owner not null or source in WHATSAPP, MESSENGER) |
| branch | FK Branch | |
| assigned_at, first_response_at | datetime, null | SLA timer starts at `assigned_at`; unassigned leads have no timer and notify pick-up users instead |
| loss_reason | FK LossReason, null | required when stage = LOST |
| loss_note | text | |
| closed_at | datetime, null | |

**Stage state machine**

```text
NEW ⇄ CONTACTED ⇄ REQUIREMENT_COLLECTED ⇄ QUALIFIED ⇄ OFFER_SENT ⇄ FOLLOW_UP
          (any open stage may move to any other open stage)
any open stage ──► WON   (automatic when an invoice for this lead is confirmed, or manual)
any open stage ──► LOST  (requires loss_reason)
WON / LOST ──► previous open stage   (reopen: Sales Manager or above only)
```

Automatic move: invoice confirmed → WON. OFFER_SENT is set by hand (price shared by message or call). First
outbound interaction or move past NEW sets `first_response_at`.

**Rule**: at most one open lead per (customer, service) — `UniqueConstraint(customer, service, condition: stage
not in (WON, LOST) and customer not null and deleted_at is null)`; a new inbound message for an existing open lead appends
to it (spec edge case).

### LeadStageChange
lead, from_stage, to_stage, changed_by (null = system), reason (e.g. `REASSIGNED`, `AUTO_INVOICE_CONFIRMED`),
previous_owner, new_owner.

### LossReason (A)
name, is_active, sort_order. Seeded: price, chose competitor, no response, plan cancelled, visa
ineligible, other.

### AssignmentRule (A)
| Field | Type | Rules |
|---|---|---|
| name, priority | str, int | lowest priority number wins |
| service (choice, blank = any), branch (FK, null = any) | | match criteria |
| strategy | MANUAL, ROUND_ROBIN, FIXED_USER | |
| pool | M2M User | eligible, active users |
| last_assigned_index | positive int | changed under `select_for_update()` |
| response_minutes | int, null | overrides company default |
| is_active | bool | |

### FollowUp (SD, A)
| Field | Type | Rules |
|---|---|---|
| lead | FK Lead, null, `SET_NULL` | one of lead/customer required — `CheckConstraint` |
| customer | FK Customer, null, `PROTECT` | |
| assigned_to | FK User | |
| due_at | datetime | indexed |
| channel | CALL, WHATSAPP, MESSENGER, EMAIL, MEETING | |
| note | text | |
| status | PENDING, DONE, CANCELLED | indexed |
| reminded_at, completed_at | datetime, null | |
| outcome | text | |

*Derived*: overdue = `status = PENDING and due_at < now` (`FollowUp.objects.overdue(now)`); not stored.

---

## messaging

### ChannelAccount (A)
channel (WHATSAPP, MESSENGER, SMS, EMAIL), display_name, external_id (phone-number id / page id), branch (null =
all), env_prefix (e.g. `WA_MAIN` → secrets read from env `WA_MAIN_ACCESS_TOKEN`, `WA_MAIN_APP_SECRET`,
`WA_MAIN_VERIFY_TOKEN`; secrets are never stored in the database — Constitution VI), is_active.

### InboundEvent
channel_account, kind (MESSAGE, STATUS, ECHO, EDIT, DELETE), provider_event_id (**unique** → idempotent
retries; the provider message id for messages and echoes, `<message id>:<status>` for status callbacks),
raw_payload (JSON, identity data not logged), received_at, processed_at, status (PENDING, PROCESSED, FAILED),
error.

### Conversation (UUID) — FR-019a, FR-019b, research R25
One ongoing chat between one contact and one channel account. Never deleted (messages are business history).

| Field | Type | Rules |
|---|---|---|
| channel_account | FK ChannelAccount, `PROTECT` | `related_name="conversations"` |
| contact_external_id | str | WhatsApp `wa_id` or Messenger PSID; `UniqueConstraint(channel_account, contact_external_id)` named `messaging_conversation_one_per_contact` |
| contact_name | str, blank | profile name from the channel (*snapshot*: name at first contact; the customer's name is the source of truth once linked) |
| customer | FK Customer, null, `PROTECT` | set by `ingest_inbound_message` (always set once processed; null only while the first event is pending) |
| branch | FK Branch, `PROTECT` | from the channel account, else the customer's branch; used by the BRANCH data level |

*Derived* (queryset annotations, `Conversation.objects.with_inbox_fields(user)`):
- `owner` = owner of the customer's open lead on this channel (latest), else `customer.owner`; null = unassigned.
- `last_message_at`, `last_message_preview` = newest `Interaction` on the conversation (`Subquery` + `OuterRef`,
  backed by the index `messaging_interaction_conv_time`).
- `last_inbound_at` = newest INBOUND interaction; `reply_window_ends_at = last_inbound_at + 24 h`;
  `window_open = now < reply_window_ends_at`.
- `unread_count` (for the requesting user) = INBOUND interactions that **arrived** (`created_at`) after
  that user's `ConversationRead.last_read_at` (all inbound when no row); arrival time is used so a late,
  out-of-order message still counts as unread.
- `visible_to(user)`: `own` → derived owner = user; `team` → owner in reporting tree; `branch` →
  `branch = user.branch`; `company` → all; plus unassigned conversations when the user has
  `messaging.view_unassigned_conversation`.

### ConversationRead — FR-019f
conversation (FK, `CASCADE`, `related_name="reads"`), user (FK User, `CASCADE`), last_read_at (datetime).
`UniqueConstraint(conversation, user)` named `messaging_conversationread_once_per_user`. Updated (with
`update_or_create`) when the user opens the conversation or a poll returns new messages while it is open.

### Interaction (SD — calls and notes only; channel messages are never deleted)
| Field | Type | Rules |
|---|---|---|
| customer | FK Customer, null | |
| lead | FK Lead, null | |
| conversation | FK Conversation, null, `PROTECT`, `related_name="messages"` | set for every WhatsApp/Messenger message and for internal notes written inside a conversation (FR-019a, FR-019h) |
| channel | WHATSAPP, MESSENGER, SMS, EMAIL, CALL, NOTE, SYSTEM | |
| direction | INBOUND, OUTBOUND, INTERNAL | INTERNAL = never sent (notes) |
| message_type | TEXT, IMAGE, DOCUMENT, AUDIO, VIDEO, TEMPLATE, STICKER, LOCATION, CONTACT, REACTION, UNSUPPORTED, blank | blank for calls/notes; non-displayable types store a label in `body` ("Location shared") |
| author | FK User, null | null = customer, system, or a reply sent outside the system (Messenger echo, labelled) |
| body | text | |
| documents | M2M customers.CustomerDocument (`related_name="interactions"`) | vault documents shared in an outbound message (invoice, receipt, refund note) |
| provider_message_id | str, blank | indexed (status callbacks); `UniqueConstraint(conversation, provider_message_id, condition: provider_message_id ≠ "")` named `messaging_interaction_once_per_message` |
| delivery_status | QUEUED, SENT, DELIVERED, READ, FAILED, blank | outbound only; moves forward only (READ never goes back to DELIVERED) |
| occurred_at | datetime, indexed | the time the **sender** sent it (provider timestamp), not arrival time — timeline and conversation order |
| edited_at, deleted_by_customer_at | datetime, null | set when the channel reports a customer edit/unsend; the received body is kept (FR-019h) |

Indexes: `messaging_msg_conv_time` (Django limits index names to 30 characters) on (`conversation`, `occurred_at`) — conversation pages, last
message and unread count. Rule: the service layer refuses `edit`/`delete` on rows with a `conversation` and
channel WHATSAPP/MESSENGER; no route offers it.

### MessageAttachment — FR-019g
| Field | Type | Rules |
|---|---|---|
| interaction | FK Interaction, `CASCADE`, `related_name="attachments"` | |
| kind | IMAGE, DOCUMENT, AUDIO, VIDEO | |
| provider_media_id | str, blank | inbound media id used by `fetch_media` |
| file | FileField, blank | private, under `media/messages/<yyyy>/<mm>/<uuid>`; never publicly reachable; served by a scoped view |
| original_name, mime_type | str, blank | |
| size_bytes | positive int, null | ≤ 16 MB (WhatsApp media limit); larger inbound media stored as a "file too large" label |
| download_status | PENDING, DONE, FAILED | inbound media is downloaded by `download_message_media` (retried) |
| saved_document | FK customers.CustomerDocument, null, `PROTECT`, `related_name="source_attachments"` | set by "Save to documents"; one attachment saves at most once |

### OutboundMessage
customer, interaction (OneToOne Interaction, null, `PROTECT`, `related_name="outbound"` — the conversation
message this send delivers; null for automated messages not shown in a conversation), template (FK
MessageTemplate, null for free-form replies), channel, rendered_body, template_params (JSON list, *snapshot* of
the WhatsApp template parameters in placeholder order — research R8),
context_object (generic FK: invoice, follow-up …; `content_type` `PROTECT`), status (QUEUED, SENT, FAILED, SKIPPED_NO_CONSENT,
SKIPPED_OUTSIDE_WINDOW), attempts, last_error, sent_at, fallback_of (FK self, SMS fallback for a failed
WhatsApp), scheduled_for (datetime, null — the occasion an automated message belongs to, e.g. the birthday
date at 09:00; null for staff replies and document shares). `UniqueConstraint(template, customer,
content_type, object_id, scheduled_for, condition: scheduled_for is not null)` named
`messaging_outboundmessage_once_per_occasion` prevents duplicate automated messages.

---

## vendors

### Vendor (UUID, SD, A)
| Field | Type | Rules |
|---|---|---|
| name | str | unique per vendor_type, case-insensitive — `UniqueConstraint(Lower("name"), "vendor_type", condition: deleted_at is null)` |
| vendor_type | AIRLINE, CONSOLIDATOR, HOTEL, TRANSPORT, VISA_PARTNER, HOSPITAL, UNIVERSITY, UMRAH_AGENT, TOUR_OPERATOR, OTHER | |
| contact_person, phone, email, address | | |
| default_payment_days | int, null | used to default `vendor_cost_due_date` when no travel date |
| notes | text | |
| is_active | bool | inactive vendors cannot be picked on new lines |

*(P2 adds stored portal credentials and access history; P3 adds performance/issue log.)*

### VendorOpeningBalance (UUID, A)
vendor (OneToOne), direction (`MUSAFIR_OWES` | `VENDOR_OWES`), amount (> 0), as_of_date, note, created_by.
Shown as the first vendor-ledger row (R17, FR-032a); never on the profit & loss.

### VendorPayment (UUID, A; never deleted — FR-007)
| Field | Type | Rules |
|---|---|---|
| number | `VPY-…` | |
| vendor | FK Vendor | |
| amount | Decimal > 0 | |
| paid_on | date | |
| method | CASH, BANK_TRANSFER, BKASH, NAGAD, CARD | |
| paying_account | FK finance.MoneyAccount, `PROTECT` | kind must match `method` |
| reference | str | required except CASH; duplicate (method, reference) warns |
| branch, paid_by | | |
| note | text | |

### VendorPaymentAllocation (optional)
payment (`CASCADE`), invoice_line (FK sales.InvoiceLine, `PROTECT`), amount (> 0). Σ allocations ≤ payment amount; per line ≤ the
line's unpaid vendor cost. Unallocated remainder is applied oldest-first **for display only** (R17).

**Vendor ledger** (view, not a table) = the vendor's source rows (opening balance, line costs, reissue costs,
cancellation reversals, approved vendor refunds, refunds received, payments) ordered by date with a running
balance — rows and signs in [research.md R17](research.md#r17-vendor-ledger-payments-and-dues). **Vendor balance
owed** = sum of those rows. **Vendor dues list** = per vendor: unpaid vendor costs by `vendor_cost_due_date` (oldest first)
+ pending vendor refunds.

---

## sales

### ServiceItem (A) — the service list
| Field | Type | Rules |
|---|---|---|
| name | str, unique | e.g. "Air ticket", "Saudi Umrah visa processing" |
| service_type | AIR_TICKET, VISA, TOUR, HOTEL, HAJJ_UMRAH, MEDICAL, STUDY, OTHER | selects the line-details form |
| default_price | Decimal, null | prefilled, editable |
| default_vendor | FK Vendor, null | prefilled, editable; null = direct service by default |
| is_active, sort_order | | |

### Invoice (UUID, SD — only DRAFT may be deleted, A)
| Field | Type | Rules |
|---|---|---|
| number | str, blank until confirmed | `INV-{BRANCH}-{YEAR}-{00000}`; `UniqueConstraint(number, condition: number ≠ "")` |
| customer | FK customers.Customer | required; must have a phone or email before "Save and send" |
| lead | FK crm.Lead, null | confirming moves it to WON |
| branch, owner | FK | data level |
| issue_date, due_date | date | due_date ≥ issue_date; default = issue_date |
| state | DRAFT, CONFIRMED, CANCELLED | the only stored lifecycle fact; indexed (lists filter on it) |
| vat_applies | bool | *snapshot* of `vat_enabled` at confirmation |
| vat_rate_snapshot | Decimal(5,2), null | *snapshot* of `vat_rate` at confirmation |
| cancelled_at, cancelled_by, cancel_reason | | FR-040c |
| confirmed_at, confirmed_by | | |
| share_token_issued_at | datetime, null | signed share link |
| notes | text | printed |

*Derived* (not stored — `Invoice.objects.with_totals()` annotates them with `Subquery`/`Sum`/`Coalesce`, which
work on SQLite and PostgreSQL; `invoice.totals` returns the same values for one invoice; list filters and
sorting use the annotations):

| Value | Rule |
|---|---|
| subtotal | Σ line quantity × unit_price |
| discount_total | Σ line discounts |
| reissue_total | Σ reissue customer charges (excl. VAT) |
| refund_reversal_total | Σ `revenue_reversed` of approved refunds (excl. VAT) |
| vat_amount | Σ line `vat_amount` + Σ reissue `vat_amount` − Σ refund `vat_reversed` |
| total | subtotal − discount_total + reissue_total − refund_reversal_total + vat_amount |
| amount_settled | Σ payment allocations (cash + customer credit) − Σ amounts moved to customer credit by refunds |
| balance_due | total − amount_settled (≥ 0) |
| status | DRAFT / CANCELLED from `state`; otherwise REFUNDED, PAID, PARTIALLY_PAID or UNPAID by the research R14 table |
| is_overdue | `state = CONFIRMED and due_date < today and balance_due > 0` |

### InvoiceLine (A)
| Field | Type | Rules |
|---|---|---|
| invoice | FK Invoice | |
| position | int | display order |
| service_item | FK ServiceItem, null | |
| service_type | as ServiceItem | *snapshot* of the service item's type (the item may change later); selects the line-details form |
| description | str | printed |
| pnr, ticket_no | str, blank, indexed | AIR_TICKET only; columns (not JSON) because the invoice list searches them |
| details | JSON | display-only details, never filtered or joined on; validated by the per-type form: AIR_TICKET {airline, route, return_date?}; VISA {country, visa_type}; HOTEL {hotel, city, check_in, check_out, rooms}; TOUR / HAJJ_UMRAH {package, start_date, end_date}; MEDICAL {hospital, appointment_date}; STUDY {institution, programme, intake}; OTHER {} |
| travellers | M2M customers.Traveller | must belong to the invoice's customer |
| travel_date | date, null | default vendor due date; shown on the line; filtered by the repeat-service list (FR-029), so indexed with `service_type` — `Meta.indexes` `sales_line_type_travel_idx` (`service_type`, `travel_date`) |
| quantity | positive int ≥ 1 | |
| unit_price | Decimal ≥ 0 | *snapshot* of the agreed price (the service list default may change) |
| discount | Decimal ≥ 0 | ≤ quantity × unit_price (`CheckConstraint`); % over role limit needs `approve_discount` |
| vat_amount | Decimal ≥ 0 | *snapshot*: VAT on this line at confirmation, rounded once in Python; 0 when VAT does not apply |
| vendor | FK vendors.Vendor, null, `PROTECT` | null = direct service |
| vendor_cost | Decimal, null | null with vendor set = "vendor cost missing"; hidden without `view_cost_price` |
| vendor_reference | str | vendor's invoice/ticket reference |
| vendor_cost_due_date | date, null | default travel_date or vendor.default_payment_days |
| vendor_cancellation_charge | Decimal, null | only when the invoice is cancelled |

*Derived* (`InvoiceLine.objects.with_amounts()` annotations; properties for one line):

| Value | Rule |
|---|---|
| line_total | quantity × unit_price − discount |
| current_total | line_total + Σ reissue customer charges (excl. VAT) |
| current_vendor_cost | vendor_cost + Σ reissue vendor costs |
| profit | (current_total − refund revenue reversed) − (current_vendor_cost − vendor refund amount) − Σ linked `finance.Expense.amount`; hidden without `view_cost_price` |
| status | DRAFT / CANCELLED from the invoice `state`; else REFUNDED (approved refund), REFUND_PENDING (requested refund), REISSUED (≥ 1 reissue), CONFIRMED. A rejected refund simply stops counting, so the line "returns" to its previous status. |

Lines of a confirmed invoice are never edited, **except** `vendor_cost`, `vendor_reference` and
`vendor_cost_due_date` while the cost is missing or by the vendor manager (each change is audited; ledgers and
the profit & loss read the current value — R17).

### LineReissue (UUID, A)
| Field | Type | Rules |
|---|---|---|
| line | FK InvoiceLine, `PROTECT` (`related_name="reissues"`) | line status ∈ CONFIRMED, REISSUED |
| reissued_on | date | |
| old_details, new_details | JSON | *snapshots* of the line's details (incl. PNR / ticket no.) before and after; display only |
| new_travel_date | date, null | updates `line.travel_date` (with `pnr` / `ticket_no`, the line keeps the current values; history lives here) |
| vendor_cost | Decimal ≥ 0 | 0 allowed; requires `line.vendor` if > 0 |
| customer_charge | Decimal ≥ 0 | |
| vat_amount | Decimal | *snapshot*: VAT on the charge at the invoice's VAT rate, rounded once |
| reason | str | required |
| created_by | FK User | needs `reissue_invoiceline` |

### LineRefund (UUID, A)
| Field | Type | Rules |
|---|---|---|
| line | FK InvoiceLine, `PROTECT` (`related_name="refunds"`) | one non-rejected refund per line — `UniqueConstraint(line, condition: status ≠ REJECTED)` |
| status | REQUESTED, APPROVED, REJECTED | |
| reason | str | required |
| refund_charge | Decimal ≥ 0 | ≤ line.current_total (+VAT) |
| vendor_refund_amount | Decimal ≥ 0 | 0 for direct services; ≤ line.current_vendor_cost |
| revenue_reversed | Decimal | *snapshot* at approval (R15 formula) — read by the customer ledger and the profit & loss |
| vat_reversed | Decimal | *snapshot* at approval — the VAT reversed |
| paid_for_line | Decimal | *snapshot* at approval: later payments change the apportionment, the approved refund must not |
| customer_refund_amount | Decimal | *snapshot* at approval: max(paid_for_line − refund_charge, 0) |
| customer_settlement | PENDING, PAID_OUT, KEPT_AS_CREDIT | set after approval |
| vendor_refund_status | NOT_APPLICABLE, PENDING, RECEIVED, ADJUSTED | |
| vendor_refund_settled_on, vendor_refund_method, vendor_refund_account (FK finance.MoneyAccount, null, `PROTECT`), vendor_refund_reference | | when RECEIVED |
| requested_by, approved_by, approved_at, rejected_reason | | approval needs `approve_refund`; requester ≠ approver unless super admin |

**States**: `REQUESTED → APPROVED` (snapshots the amounts; the line's derived status becomes REFUNDED) or `REQUESTED → REJECTED`
(the refund stops counting, so the line's derived status is the previous one). Vendor side: `PENDING → RECEIVED | ADJUSTED`. Customer side: `PENDING → PAID_OUT | KEPT_AS_CREDIT`
(KEPT_AS_CREDIT is the default if no payout is recorded; the money already sits in customer credit).

### Instalment (optional)
invoice (`CASCADE`), due_date, amount (> 0). Σ instalments = invoice total at confirmation (re-validated after reissue:
the reissue charge becomes a new instalment due on the reissue date unless staff choose another date). Status is
derived from settled amounts oldest-first.

### Payment (UUID, A; never deleted — `delete()` is refused, FR-007) — money received from a customer
| Field | Type | Rules |
|---|---|---|
| number | `RCP-…` (the receipt number) | |
| customer | FK Customer | |
| amount | Decimal > 0 | |
| received_on | date | |
| method | CASH, BANK_TRANSFER, BKASH, NAGAD, CARD, CUSTOMER_CREDIT | CUSTOMER_CREDIT ≤ available credit |
| receiving_account | FK finance.MoneyAccount, null, `PROTECT` | required unless CUSTOMER_CREDIT; kind must match `method` |
| reference | str | required for BANK_TRANSFER, BKASH, NAGAD, CARD; duplicate (method, reference) warns |
| received_by, branch | | |
| share_token_issued_at | | receipt share link |

*Derived*: unallocated amount = amount − Σ allocations (goes to customer credit as overpayment).

### PaymentAllocation
payment (`CASCADE`), invoice (FK, null, `PROTECT`) or opening_balance (FK customers.CustomerOpeningBalance,
null, `PROTECT`) — exactly one of the two (`CheckConstraint`), amount (> 0). Σ ≤ payment amount; per invoice ≤
its balance due (checked in the service under `select_for_update()`).

### CustomerRefundPayout (UUID, A; never deleted — `delete()` is refused)
number (`RFN-…`, the refund note), refund (FK LineRefund, null — null for a payout of general credit),
customer, amount (≤ available customer credit), paid_on, method (CASH, BANK_TRANSFER, BKASH, NAGAD, CARD),
paying_account (FK finance.MoneyAccount, `PROTECT`), reference, paid_by, share_token_issued_at.

**Customer ledger** (view, FR-026) = the customer's source rows with a running balance (research R18).
**Customer credit** (derived) = unallocated payment amounts + approved refunds' `customer_refund_amount` +
opening balance when `MUSAFIR_OWES` − `CUSTOMER_CREDIT` payments − refund payouts (≥ 0); shown on the profile
and offered as a payment method on new invoices.

---

## finance (simple accounting — Release 1)

No chart of accounts, journal or double-entry (spec clarification 2026-11-24). Three small tables; the expense
report and the profit & loss statement are derived queries ([research.md R23](research.md#r23-expenses-expense-report-and-profit--loss)).

### MoneyAccount (A)
| Field | Type | Rules |
|---|---|---|
| name | str(80) | unique, case-insensitive — `UniqueConstraint(Lower("name"))`; e.g. "Cash – Dhaka office", "City Bank current" |
| kind | CASH, BANK, BKASH, NAGAD, CARD | the payment method must match: CASH ↔ CASH, BANK_TRANSFER ↔ BANK, BKASH ↔ BKASH, NAGAD ↔ NAGAD, CARD ↔ CARD (checked in services) |
| branch | FK company.Branch, null, `PROTECT` | null = usable by every branch |
| is_active | bool | inactive accounts cannot be picked on new records |

A label only: no balance is stored or shown (cash books and reconciliation are out of scope). Referenced by
`Payment.receiving_account`, `VendorPayment.paying_account`, `CustomerRefundPayout.paying_account`,
`LineRefund.vendor_refund_account` and `Expense.paid_from` (all `PROTECT`).

### ExpenseCategory (A)
| Field | Type | Rules |
|---|---|---|
| name | str(60) | unique, case-insensitive — `UniqueConstraint(Lower("name"))` |
| is_active | bool | inactive categories cannot be picked on new expenses |
| sort_order | positive int | order on forms and reports |

Seeded (FR-055a): Office rent, Salaries & wages, Utilities, Internet & phone, Marketing & ads, Transport & fuel,
Office supplies, Bank & wallet charges, Government & licence fees, Staff food & entertainment, Repairs &
maintenance, Booking-related costs, Other. `Expense.category` is `PROTECT`, so a category in use cannot be
deleted; the UI offers deactivate only.

### Expense (UUID, SD, A)
| Field | Type | Rules |
|---|---|---|
| number | `EXP-{BRANCH}-{YEAR}-{00000}` | unique; issued on save through `DocumentSequence` (no drafts) |
| spent_on | date, indexed | the date used by the expense report and the profit & loss; not in the future (form validation) |
| category | FK ExpenseCategory, `PROTECT` (`related_name="expenses"`) | must be active when chosen |
| amount | Decimal(12,2) | > 0 — `CheckConstraint` `finance_expense_amount_positive` |
| paid_from | FK MoneyAccount, `PROTECT` (`related_name="expenses"`) | must be active and allowed for the branch |
| payee | str(120), blank | used by the duplicate warning (case-insensitive) |
| note | text, blank | |
| receipt | file, blank | private storage `media/receipts/` (UUID name), PDF/JPEG/PNG by magic bytes, ≤ 10 MB; served only through a permission-checked view |
| invoice_line | FK sales.InvoiceLine, null, `PROTECT` (`related_name="expenses"`) | optional; the line must be on a CONFIRMED invoice; lowers that line's profit (FR-059) |
| branch | FK company.Branch | default: the recording user's branch; data level |
| owner | FK users.User | the user who recorded it; data level |

Index: (`branch`, `spent_on`) for the branch-filtered report and P&L; `spent_on` alone for the all-branches
range and the duplicate check. Soft-deleted expenses are excluded from every list and report and can be
restored; numbers are never reused.

*Derived* (nothing stored):

| Value | Rule |
|---|---|
| Expense report | `Sum(amount)` by category for the range and for the comparison range (previous calendar month for a whole month, else the same number of days before — research R23); `TruncMonth` totals for the last 12 months; detail rows (research R23) |
| Profit & loss | Sales, Vendor costs, Gross profit, Expenses, Net profit by the source table in research R23 |
| VAT note | Σ line and reissue `vat_amount` − Σ refund `vat_reversed` in the range |
| Vendor-cost-missing warning | count of CONFIRMED lines in the range with `vendor` set and `vendor_cost` null |

---

## Worked example (spec US4 + US5 + US6, used as fixed test data)

| Step | Invoice total / settled / balance / status | Line status | Vendor (ABC) balance owed | Line profit |
|---|---|---|---|---|
| Confirm: ticket 80,000 (cost 72,000) + visa fee 3,000 | 83,000 / 0 / 83,000 / UNPAID | CONFIRMED | 72,000 | 8,000 + 3,000 |
| Payment 50,000 cash | 83,000 / 50,000 / 33,000 / PARTIALLY_PAID | | 72,000 | |
| Payment 33,000 bKash | 83,000 / 83,000 / 0 / PAID | | 72,000 | |
| Reissue ticket: vendor 5,000, customer 6,500 | 89,500 / 83,000 / 6,500 / PARTIALLY_PAID | REISSUED | 77,000 | 9,500 + 3,000 |

US4-7 refund (separate invoice: ticket 80,000 fully paid, cost 72,000; vendor returns 65,000; charge 10,000):
revenue reversed 70,000 → customer credit 70,000; vendor refund pending 65,000 (vendor balance 72,000 −
65,000 = 7,000 owed); line REFUNDED; profit 3,000; invoice REFUNDED once the line is the only one. On the
profit & loss of the month this all happens in, that ticket adds sales 10,000, vendor costs 7,000.

Story 6 profit & loss (the four rows above in one month, plus expenses Office rent 6,000 from the bank and
Internet & phone 1,500 in cash): sales 89,500 (air ticket 86,500, visa 3,000), vendor costs 77,000 (air ticket),
gross profit 12,500, expenses 7,500, **net profit 5,000**. Expense report: Office rent 6,000 (80%), Internet &
phone 1,500 (20%).

---

## Later-release entities (outline only — not built in Release 1)

| App | Entities |
|---|---|
| operations (P2) | ServiceCase (per confirmed invoice line, service-line stages), ChecklistTemplate/Item, CaseDocumentCheck, Task, CalendarEvent, VisaMailbox + LinkedEmail, CorporateTravelRequest + monthly bill, VendorCredential (encrypted, access history) |
| reports (P3) | report definitions + export jobs (Excel/PDF), customer statement, refund report, vendor performance, VendorIssue log |
| hr (P3) | Employee (extends StaffProfile), AttendanceRecord, BiometricDevice, LeaveType/Balance/Request, SalaryStructure, Advance, CommissionRule, PayrollRun (approval creates `finance.Expense` rows under Salaries & wages), Payslip, SalesTarget |
| investments (P3) | Investor (+ read-only portal user), Investment, ProfitDistribution (from P&L net profit), Loan, LoanInstalment (interest part creates a `finance.Expense`) |
| ai (P3) | KnowledgeArticle, AIConversation, Handover, InsightAlert, NextBestAction; automatic lead score (`score_source = AI`) |
