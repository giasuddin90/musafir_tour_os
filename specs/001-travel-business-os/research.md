# Research: Musafir Travel Business OS — Release 1

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-11-23

Each entry records the decision, why it was chosen, and what else was considered. Every unknown from the
Technical Context is resolved here; no NEEDS CLARIFICATION items remain.

---

## R1. Framework and versions

- **Decision**: Python 3.12, Django 5.2 LTS (latest 5.2.x patch pinned at implementation), PostgreSQL 16,
  psycopg 3, Bootstrap 5.3.8, Bootstrap Icons 1.13.1, all pinned exactly; vendor assets served from
  `static/vendor/`.
- **Rationale**: The constitution fixes Django 5.x; 5.2 is the long-term-support line (security fixes into
  2028), which suits a business system expected to run for years.
- **Alternatives considered**: Django 5.1 (shorter support); Django 6.x (outside the constitution's stack table
  — would need an amendment).

## R2. Background and scheduled work

- **Decision**: Celery 5.5 with Redis 7 as broker; the beat schedule is defined in `config/celery.py`
  (no database scheduler). Tasks are thin wrappers that call service functions.

  | Task | Schedule (Asia/Dhaka) | Spec |
  |---|---|---|
  | `crm.reassign_unanswered_leads` | every 5 min | FR-021 |
  | `crm.send_follow_up_reminders` / `crm.mark_overdue_follow_ups` | every 5 min | FR-022 |
  | `sales.flag_overdue_invoices` | daily 00:15 | FR-039 |
  | `messaging.send_payment_due_reminders` | daily 10:00 | FR-028 |
  | `customers.passport_expiry_alerts` | daily 08:00 | FR-027 |
  | `messaging.send_travel_date_reminders`, `messaging.send_occasion_greetings` | daily 09:00 | FR-028 |
  | `messaging.process_inbound_event` | on webhook | FR-015 |
  | `messaging.send_outbound_message` (retry ×5, exponential back-off) | on demand | FR-019, FR-028 |

- **Rationale**: Reminders and SLA checks need a scheduler; provider sends need retries; webhooks must return
  fast. Services stay HTTP- and Celery-free so they are unit-testable (Constitution II).
- **Alternatives considered**: cron + management commands (no retries, second scheduler); django-q2 / Huey
  (not in the constitution's stack); `django-celery-beat` (database-edited schedules are not needed — YAGNI).

## R3. Roles and Module → Action → Data Level permissions

- **Decision**:
  - *Module → Action*: Django's built-in model permissions (`view/add/change/delete`) plus custom permissions
    (`approve_*`, `export_*`, `view_cost_price`, `view_identity_documents`, `apply_discount_over_limit`) on
    `auth.Group`. Each `users.Role` is one-to-one with a Group; seed data creates the nine spec roles.
  - *Data level*: `users.RoleModuleScope(role, module, data_level)` with `own | team | branch | company`.
    Every business model gets a QuerySet method `visible_to(user)` that applies the scope for its module:
    `own` → `owner=user`; `team` → owner in the user's reporting tree (self + all reports, resolved once per
    request from `StaffProfile.reports_to`); `branch` → `branch=user.branch`; `company` → no filter.
  - Views use `ModulePermissionRequiredMixin` (module + action) and fetch objects only through
    `visible_to(user)`, so an out-of-scope id returns 404, never 403 (no existence leak).
  - Sensitive fields (cost, profit, identity numbers, documents) render through template tags/forms that
    check the specific permission; forms drop those fields for users without it.
- **Rationale**: Reuses Django auth (Constitution VII) and puts the data-level rule in one queryset per model
  (Constitution II), so lists, search, exports and later AI answers all share it (FR-002).
- **Alternatives considered**: django-guardian object permissions (row-level grants are far heavier than four
  scope levels); django-rules (adds a dependency for logic that fits in one queryset method).

## R4. Sign-in and password reset

- **Decision**: Django's built-in authentication with an email-as-username custom user. Sign-in is email +
  password only, with no second factor. Django's password validators enforce at least 8 characters, not
  common, not all-numeric. Failed sign-ins are counted per email + IP in the cache: 10 failures in 15 minutes
  locks that pair for 15 minutes. **No self-service reset**: Django's password-reset URLs are not included.
  The super admin (superuser / `users.reset_password` permission) sets a new password on the user's settings
  page using Django's `SetPasswordForm`, which ends the user's other sessions. The reset is audited without
  the password. Users change their own password with Django's `PasswordChangeForm` (current password
  required). If the super admin is locked out, the operator runs `manage.py changepassword` on the server.
- **Rationale**: The client asked for a simple sign-in (clarification of 2026-11-23). Everything above is a
  Django built-in, so no extra dependency is needed and email/SMS delivery is not involved (Constitution VII).
- **Alternatives considered**: SMS one-time codes for privileged roles (dropped at the client's request);
  emailed reset links (dropped: staff often share mailboxes, and the client wants resets controlled
  centrally).

## R5. Identity numbers and uploaded documents

- **Decision**:
  - **Fields** (passport number, NID number): `EncryptedTextField` (Fernet via `cryptography.MultiFernet`,
    keys from env `FIELD_ENCRYPTION_KEYS`, first key encrypts, all keys decrypt → key rotation). For duplicate
    matching each encrypted identifier also stores a **keyed hash** (`HMAC-SHA256` with env
    `LOOKUP_HASH_KEY`) on a normalised value, indexed for exact-match lookups.
  - **Files** (client decision, 2026-11-23: keep simple): Django's default `FileSystemStorage` writes normal,
    **unencrypted** files to `MEDIA_ROOT/documents/` with random UUID file names, outside the code tree and
    outside any public URL (Nginx never serves this folder). A view checks `view_identity_documents` +
    `visible_to(user)` and returns the file with `FileResponse` (`Content-Disposition: inline`,
    `Cache-Control: no-store`). Viewing is **not** audited.
  - Upload validation: PDF/JPEG/PNG only (checked by magic bytes, not extension), ≤ 10 MB.
  - Logging filter strips passport/NID patterns from log records (Constitution VI).
- **Rationale**: FR-006 keeps passport/NID numbers encrypted (the hash keeps FR-018 matching possible without
  decrypting every row); files use plain Django storage because the client asked for simplicity, and access
  control alone keeps them private.
- **Alternatives considered**: encrypting uploaded files and auditing every view (dropped at the client's
  request); PostgreSQL `pgcrypto` for fields (keys would travel in SQL); django-cryptography /
  django-fernet-fields (unmaintained).

## R6. Audit trail

- **Decision**: Own `audit` app. `AuditEntry` rows store actor, action
  (`create|update|delete|restore|approve|sign_in|sign_in_failed|sign_out|password_reset|password_changed|
  export`), target
  (content type + object id), changed fields as `{field: [old, new]}` JSON with sensitive fields masked
  (`"••••1234"`), IP address, user agent and timestamp. An `AuditedModel` mixin computes the diff in `save()`;
  sign-in events come from Django's `user_logged_in`, `user_logged_out` and `user_login_failed` signals;
  approvals and exports call `audit.services.record()` explicitly. A migration installs a PostgreSQL
  trigger that raises on `UPDATE` or `DELETE` of `audit_auditentry`.
- **Rationale**: FR-005 needs logins and approvals, not just model diffs, and true immutability.
- **Alternatives considered**: django-auditlog (model changes only, extra glue for the other events, still not
  immutable); django-simple-history (full row copies per change — heavy and harder to mask).

## R7. Pluggable lead channels and the inbound pipeline

- **Decision**: `messaging.providers.base.InboundChannel` and `OutboundChannel` interfaces. Release 1 ships
  `WhatsAppCloudChannel` (Meta WhatsApp Business Cloud API) and `MessengerChannel` (Meta Messenger Platform).
  Pipeline: webhook view verifies signature → stores raw `InboundEvent` (unique on provider message id, so Meta
  retries are idempotent) → returns `200` → Celery task normalises into a channel-neutral `InboundMessage`
  (channel, sender id, display name, phone if any, text, attachments, timestamp) → `crm.services.
  ingest_inbound_message()` finds/creates the customer and open lead and appends an `Interaction`.
  New channels (website form, Instagram, email) are added by writing one class and registering it in the
  `CHANNELS` setting — pipeline, assignment, scoring and timeline do not change (FR-015a).
- **Rationale**: One normalised message shape is what makes channels pluggable; storing the raw event first
  means no message is lost if processing fails (SC-001).
- **Alternatives considered**: third-party inbox SaaS (cost, data leaves the system);
  WhatsApp on-premises API (deprecated by Meta).

## R8. Meta messaging rules that shape the design

- **Decision**:
  - Webhook verification: `GET` with `hub.mode=subscribe`, `hub.verify_token`, `hub.challenge`; every `POST` is
    rejected unless `X-Hub-Signature-256` matches HMAC-SHA256 of the raw body with the app secret.
  - **24-hour customer-service window**: free-form replies only within 24 h of the customer's last message.
    Outside it, WhatsApp allows only **pre-approved template messages**, so every automated reminder
    (`MessageTemplate`) stores the approved WhatsApp template name and its parameter order (English).
    Messenger outside 24 h is effectively closed for reminders, so **reminders go by WhatsApp, then SMS
    fallback**, never Messenger.
  - Messenger contacts have a page-scoped id, not a phone number; such leads are matched by that id and staff
    are prompted to collect a phone number before quotation.
  - Inbound "STOP"/"UNSUBSCRIBE" on WhatsApp sets the customer's consent to withdrawn (spec edge case).
- **Rationale**: Prevents building reminders that Meta would block and keeps the consent rule (FR-008).
- **Alternatives considered**: free-form reminders (rejected by Meta outside 24 h).

## R9. SMS and email providers

- **Decision**: `SmsProvider` interface with `ConsoleSmsProvider` (development/tests) and one HTTP adapter
  for the Bangladeshi SMS gateway Musafir contracts (selected by env `SMS_PROVIDER`; the adapter is a single
  class written against that vendor's API once the account is provided — listed as a dependency in the spec).
  Email uses Django's built-in email backend (SMTP via env; console backend in development).
- **Rationale**: The spec leaves the vendor to the client; the interface makes the choice a configuration and
  one small class (Constitution II).
- **Alternatives considered**: hard-coding one vendor now (lock-in before the client chooses).

## R10. Lead assignment and no-response reassignment

- **Decision**: `AssignmentRule` rows ordered by priority, matching on service and/or branch, each
  with a strategy (`manual | round_robin | fixed_user`) and a pool of eligible users. Round-robin keeps a
  `last_assigned_index` updated under `select_for_update`. A lead counts as "responded" when its owner logs an
  outbound interaction or moves it past *New*. If not responded within the rule's `response_minutes`
  (default 30, set in `CompanySettings`), it is reassigned to the next eligible user, both users are notified,
  and the change is recorded in `LeadStageChange`/`AuditEntry`. Leads are not reassigned outside each branch's
  working hours (configured per branch) — the timer pauses.
- **Rationale**: Covers FR-021 with a small, testable rule table; pausing outside working hours avoids
  reassigning every night-time WhatsApp lead.
- **Alternatives considered**: weighted/least-loaded assignment (not requested — YAGNI).

## R11. Lead stages and manual score

- **Decision**: Stage is a `TextChoices` with an allowed-transition map on the model. Any open stage can move to
  any other open stage; *Won*/*Lost* close the lead; reopening is a Sales Manager action. *Lost* requires a
  `LossReason`. Stage changes happen automatically when a quotation is sent (→ Quotation Sent) and when an
  invoice is issued from the lead's quotation (→ Won). Score is a nullable `HOT | WARM | COLD` set by the
  salesperson (clarification Q4), with `score_source = manual` kept so automatic AI scoring can be added later
  without a schema change.
- **Rationale**: Matches the PRD pipeline and the clarification; avoids a rigid one-way machine that frustrates
  real sales work.

## R12. Duplicate detection

- **Decision**: Normalise phones to E.164 with `phonenumbers` (default region BD), emails to lower case,
  passport numbers to upper case without spaces (then keyed hash). On lead/customer creation:
  - exactly one existing customer matches on any identifier and none conflict → link automatically;
  - identifiers point to **different** customers → create a `DuplicateFlag` for staff to resolve; never merge
    automatically.
  Merging (staff action) moves leads, travellers, documents, interactions, invoices and ledger lines to the
  surviving customer inside one transaction and soft-deletes the other with a pointer to the survivor.
- **Rationale**: FR-018 and the spec's duplicate edge case.

## R13. Money, VAT, numbering and rounding

- **Decision**:
  - `DecimalField(max_digits=12, decimal_places=2)` everywhere; quantize with `ROUND_HALF_UP` at line level.
  - Display filter `{{ amount|bdt }}` → `৳1,50,000.00` (South Asian lakh grouping, two decimals on documents;
    `৳1,50,000` in dashboards via `bdt:0`); English digits only.
  - **VAT** (clarification Q2): `CompanySettings.vat_enabled` and `vat_rate`. When enabled at issue time the
    invoice snapshots the rate and computes `vat_amount = round(taxable_amount × rate)` on the invoice subtotal
    after discount, shown as its own line; changes never alter issued invoices.
  - **Numbers**: gapless per branch and year via `core.DocumentSequence` locked with `select_for_update`:
    `QT-DHK-2026-00042`, `INV-DHK-2026-00123`, `RCP-…`, `CN-…`. Drafts have no number until issued.
- **Rationale**: Constitution V; gapless numbers are expected by auditors; snapshots keep history stable.
- **Alternatives considered**: Western grouping `৳150,000` (less familiar to Bangladeshi staff and customers).

## R14. Inventory without overselling

- **Decision**: `InventoryItem.quantity_available` with a `CheckConstraint(quantity_available >= 0)`. Selling
  locks the row (`select_for_update`) inside the invoice-issue transaction, checks availability, decrements,
  and writes an `InventoryMovement`. Cancelling via credit note writes a reverse movement. Held quotations do
  **not** reserve stock (only issued invoices do).
- **Rationale**: Two counters selling the last seat → exactly one succeeds (spec edge case, SC-012).
- **Alternatives considered**: optimistic version column (more retries/UX friction for the same guarantee).

## R15. Ledger core in Release 1

- **Decision**: `ledger.Account` (chart seeded with standard travel-agency accounts: Cash, Bank, bKash, Nagad,
  Card clearing, Accounts Receivable, Customer Advances, Accounts Payable, Revenue per service line, Service
  Charge Income, VAT Payable, Opening Balance Equity, Inventory/Prepaid Purchases). `JournalEntry` +
  `JournalLine` with a DB constraint that each line is either debit or credit, and a service-level check that
  each entry balances before commit. Posting rules (all automatic, inside the same transaction as the source
  document):

  | Event | Debit | Credit |
  |---|---|---|
  | Invoice issued | Accounts Receivable (total) | Revenue (selling price excl. service charge), Service Charge Income, VAT Payable |
  | Payment recorded | Cash/Bank/bKash/Nagad/Card clearing (receiving account) | Accounts Receivable (allocated) / Customer Advances (unallocated) |
  | Credit note | reverse of invoice lines | |
  | Customer opening balance (owed to Musafir) | Accounts Receivable | Opening Balance Equity |
  | Vendor purchase → inventory | Inventory/Prepaid Purchases | Accounts Payable |
  | Inventory sold | Cost of Sales (service line) | Inventory/Prepaid Purchases |

- **Rationale**: FR-041 requires every payment to post to accounts; building the posting core now means the P2
  accounts module reads complete books (SC-009) instead of reconstructing history.
- **Alternatives considered**: post later by backfill (error-prone, breaks the "no manual double entry" goal).

## R16. Invoices, receipts and sharing

- **Decision**: Service-specific invoice layouts are print-optimised HTML templates (`layouts/print.html` +
  `sales/print/<service>.html`) using `@media print`. Service-specific line details (PNR, ticket number, route,
  passenger; visa country and type; hotel and dates; package name; etc.) are stored in `InvoiceLine.details`
  (JSON) validated by one Django Form per service line. Sharing by WhatsApp/SMS/email sends a **signed,
  expiring link** (Django `TimestampSigner`, 30 days) to a read-only public page for that invoice/receipt; the
  page shows no cost or internal data. PDF generation is deferred to the P3 reports release.
- **Rationale**: Avoids a PDF engine in Release 1 while meeting "printed" and
  "shareable" (FR-038, FR-042).
- **Alternatives considered**: WeasyPrint now (system libraries in the image, slower; revisit for P3 exports);
  one table per service line item (seven near-identical tables).

## R17. Localisation

- **Decision**: English only (client decision, 2026-11-23). `LANGUAGE_CODE = "en"`, `USE_I18N = True`, no
  `LocaleMiddleware`, no language switch, no Bangla catalogue or font. User-facing strings are still wrapped in
  `{% translate %}`/`gettext` because Constitution III requires it, so Bangla could be added later without
  touching templates. `MessageTemplate` has one English body per key and channel.
- **Rationale**: FR-079 (English only) while staying compliant with Constitution III.
- **Alternatives considered**: removing translation wrappers entirely (would violate Constitution III and needs
  an amendment).

## R18. Deployment, backups and availability

- **Decision**: docker-compose services `web` (Gunicorn), `worker`, `beat`, `db` (PostgreSQL 16), `redis`,
  `nginx`. Daily `pg_dump` + `MEDIA_ROOT/documents/` archive to off-site object storage, kept 30 days;
  quarterly restore drill (SC-008). Health check endpoint `/healthz` (DB + Redis). Sentry-style error
  reporting is optional and off by default (no data leaves without client approval).
- **Rationale**: Matches the constitution's runtime row and the 99.5% target for a single-company system.

## R19. Testing approach

- **Decision**: factories per model (`tests/factories/`), `time-machine` for clocks (SLA, reminders, expiry),
  `responses` to mock provider HTTP, Celery `task_always_eager` in tests, webhook tests using recorded Meta
  payload fixtures with computed signatures. Money paths (`sales`, `ledger`, `inventory`) at 100% branch
  coverage; a concurrency test for last-seat selling uses two DB connections (`TransactionTestCase`).
- **Rationale**: Constitution IV.
