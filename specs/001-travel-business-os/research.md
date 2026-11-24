# Research: Musafir Travel Business OS — Release 1

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-11-24

Each entry records the decision, why it was chosen, and what else was considered. Every unknown from the
Technical Context is resolved here; no NEEDS CLARIFICATION items remain. R14–R19 are new in this revision
(sales redesign: no quotations, no POS, no inventory).

---

## R1. Framework and versions

- **Decision**: Python 3.12, Django 5.2 LTS (latest 5.2.x patch pinned at implementation), SQLite for
  development and the default test run, PostgreSQL 16 in production and CI (the code runs on both —
  Constitution VIII), psycopg 3, Bootstrap 5.3.8, Bootstrap Icons 1.13.1, all pinned exactly; vendor assets served from
  `static/vendor/`.
- **Rationale**: The constitution fixes Django 5.x; 5.2 is the long-term-support line (security fixes into
  2028), which suits a business system expected to run for years.
- **Alternatives considered**: Django 5.1 (shorter support); Django 6.x (outside the constitution's stack table
  — would need an amendment).

## R2. Background and scheduled work

- **Decision**: Celery 5.5 with Redis 7 as broker; the beat schedule is defined in `core/celery.py`
  (no database scheduler). Tasks are thin wrappers that call service functions.

  | Task | Schedule (Asia/Dhaka) | Spec |
  |---|---|---|
  | `crm.reassign_unanswered_leads` | every 5 min | FR-021 |
  | `crm.send_follow_up_reminders` / `crm.notify_overdue_follow_ups` | every 5 min | FR-022 |
  | `sales.notify_overdue_invoices` | daily 00:15 | FR-039 |

  Overdue is *derived* (data-model.md), never stored: these jobs only send staff notifications,
  de-duplicated by `Notification.dedupe_key`.
  | `vendors.alert_vendor_dues` | daily 09:30 | FR-033 |
  | `customers.passport_expiry_alerts` | daily 08:00 | FR-027 |
  | `messaging.send_occasion_greetings` | daily 09:00 | FR-028 |

  No automatic customer reminders for payments due, missing documents, travel dates or visa status (removed
  from scope, spec clarification 2026-11-24).
  | `messaging.process_inbound_event` | on webhook | FR-015 |
  | `messaging.send_outbound_message` (retry ×5, exponential back-off) | on demand | FR-019, FR-028 |

- **Rationale**: Reminders and SLA checks need a scheduler; provider sends need retries; webhooks must return
  fast. Services stay HTTP- and Celery-free so they are unit-testable (Constitution II).
- **Alternatives considered**: cron + management commands (no retries, second scheduler); django-q2 / Huey
  (not in the constitution's stack); `django-celery-beat` (database-edited schedules not needed — YAGNI).

## R3. Roles and Module → Action → Data Level permissions

- **Decision**:
  - *Module → Action*: Django's built-in model permissions (`view/add/change/delete`) plus custom permissions
    on `auth.Group`: `view_cost_price` (vendor, vendor cost, profit), `view_identity_documents`,
    `approve_discount` (above the role limit), `reissue_invoiceline`, `request_refund`, `approve_refund`,
    `cancel_invoice`, `reset_password`, `export_*`. Each `users.Role` is one-to-one with a Group; seed data
    creates the nine spec roles with sensible defaults (e.g. Sales Executive: request refund, reissue; Sales
    Manager and Accounts Officer: approve refund).
  - *Data level*: `users.RoleModuleScope(role, module, data_level)` with `own | team | branch | company`.
    Every business model gets a QuerySet method `visible_to(user)` that applies the scope for its module:
    `own` → `owner=user`; `team` → owner in the user's reporting tree (self + all reports, resolved once per
    request from `StaffProfile.reports_to`); `branch` → `branch=user.branch`; `company` → no filter.
  - Views use `ModulePermissionRequiredMixin` (module + action) and fetch objects only through
    `visible_to(user)`, so an out-of-scope id returns 404, never 403.
  - Cost and profit fields render through template tags/forms that check `view_cost_price`; forms drop the
    vendor-cost inputs for users without it **except** on the invoice screen where the seller enters the cost —
    there the field is shown only to roles with `view_cost_price`; others leave it for the vendor manager
    ("vendor cost missing").
- **Rationale**: Reuses Django auth (Constitution VII) and puts the data-level rule in one queryset per model,
  so lists, search, exports and later AI answers all share it (FR-002).
- **Alternatives considered**: django-guardian (row grants far heavier than four scope levels); django-rules
  (dependency for logic that fits in one queryset method).

## R4. Sign-in and password reset

- **Decision**: Django's built-in authentication with an email-as-username custom user. Email + password only,
  no second factor. Django password validators (≥ 8 characters, not common, not all-numeric). Failed sign-ins
  counted per email + IP in the cache: 10 failures in 15 minutes locks that pair for 15 minutes. **No
  self-service reset**: Django's password-reset URLs are not included. The super admin (`reset_password`)
  sets a new password with Django's `SetPasswordForm`, which ends the user's other sessions; the reset is
  audited without the password. Users change their own password with `PasswordChangeForm`. If the super admin
  is locked out, the operator runs `manage.py changepassword` on the server.
- **Rationale**: Client asked for a simple sign-in; all built-ins (Constitution VII).
- **Alternatives considered**: SMS one-time codes; emailed reset links (both dropped at the client's request).

## R5. Identity numbers and uploaded documents

- **Decision** (client decision: keep simple):
  - Passport and NID numbers are normal `CharField`s, normalised (upper case, no spaces) and indexed for exact
    duplicate lookups; **not** encrypted. Shown only to users with `view_identity_documents`; others see
    `••••1234`.
  - Files: Django's `FileSystemStorage` writes normal files to `media/documents/` (`MEDIA_ROOT`, git-ignored)
    with random UUID names, never served by Nginx. A view checks `view_identity_documents` +
    `visible_to(user)` and returns `FileResponse` (`inline`, `Cache-Control: no-store`). Viewing is not audited.
  - Upload validation: PDF/JPEG/PNG by magic bytes, ≤ 10 MB.
  - A logging filter strips passport/NID patterns from log records (Constitution VI).
- **Rationale**: Role permissions, private storage and log filtering protect identity data without keys to
  manage; no `cryptography` dependency in Release 1.
- **Alternatives considered**: field and file encryption with keyed hashes and audited views (dropped at the
  client's request). Vendor credentials (P2) will be encrypted.

## R6. Audit trail

- **Decision**: Own `audit` app. `AuditEntry` rows store actor, action (`create|update|delete|restore|approve|
  sign_in|sign_in_failed|sign_out|password_reset|password_changed|export|merge|confirm|reissue|refund|cancel`),
  target (content type + object id), changed fields as `{field: [old, new]}` JSON with sensitive values masked,
  IP address, user agent and timestamp. An `AuditedModel` mixin computes diffs in `save()`; sign-in events come
  from Django's auth signals; invoice confirm/reissue/refund/cancel and approvals call
  `audit.services.record()` explicitly. A reversible migration installs a trigger that raises on `UPDATE` or
  `DELETE` of `audit_auditentry`, one version per engine (`schema_editor.connection.vendor`): a PL/pgSQL function
  + trigger on PostgreSQL, `BEFORE UPDATE/DELETE … SELECT RAISE(ABORT, …)` on SQLite, so the rule holds on
  both (Constitution VIII).
- **Rationale**: FR-005 needs logins and approvals, not just model diffs, and true immutability.
- **Alternatives considered**: django-auditlog (model changes only, not immutable); django-simple-history (full
  row copies per change — heavy and harder to mask).

## R7. Pluggable lead channels and the inbound pipeline

- **Decision**: `messaging.providers.base.InboundChannel` and `OutboundChannel` interfaces. Release 1 ships
  `WhatsAppCloudChannel` (Meta WhatsApp Business Cloud API) and `MessengerChannel`. Pipeline: webhook view
  verifies signature → stores raw `InboundEvent` (unique on provider message id, so Meta retries are
  idempotent) → returns `200` → Celery task normalises into a channel-neutral `InboundMessage` →
  `crm.services.ingest_inbound_message()` finds/creates the customer and open lead and appends an
  `Interaction`. New channels are one class + one settings line (FR-015a). Channel secrets (access token, app
  secret, verify token) are read from env vars named by each `ChannelAccount.env_prefix`.
- **Rationale**: One normalised message shape makes channels pluggable; storing the raw event first means no
  message is lost if processing fails (SC-001).
- **Alternatives considered**: third-party inbox SaaS (cost, data leaves the system); WhatsApp on-premises API
  (deprecated by Meta).

## R8. Meta messaging rules that shape the design

- **Decision**:
  - Webhook verification: `GET` with `hub.mode=subscribe`, `hub.verify_token`, `hub.challenge`; every `POST` is
    rejected unless `X-Hub-Signature-256` matches HMAC-SHA256 of the raw body with the app secret.
  - **24-hour customer-service window**: free-form replies only within 24 h of the customer's last message.
    Outside it, WhatsApp allows only **pre-approved template messages**, so every automated message (greetings,
    document-ready links — `MessageTemplate`) stores the approved WhatsApp template name and its parameter
    order. Messenger outside 24 h is effectively closed for automated messages, so **they go by WhatsApp, then
    SMS fallback**.
  - Sharing an invoice, receipt or refund note outside the window uses an approved "document ready" template
    carrying the signed link (R19).
  - Messenger contacts have a page-scoped id, not a phone number; staff are prompted to collect a phone number
    before confirming an invoice.
  - Inbound "STOP"/"UNSUBSCRIBE" on WhatsApp sets the customer's consent to withdrawn.
- **Rationale**: Prevents building automated messages that Meta would block and keeps the consent rule (FR-008).

## R9. SMS and email providers

- **Decision**: `SmsProvider` interface with `ConsoleSmsProvider` (dev/tests) and one HTTP adapter for the
  Bangladeshi SMS gateway Musafir contracts (selected by env `SMS_PROVIDER`; the adapter is one class written
  once the account exists). Email uses Django's email backend (SMTP via env; console in development).
- **Rationale**: The vendor is the client's choice; the interface makes it configuration plus one class.

## R10. Lead assignment and no-response reassignment

- **Decision**: `AssignmentRule` rows ordered by priority, matching on service and/or branch, each with a
  strategy (`manual | round_robin | fixed_user`) and a pool of eligible users. Round-robin keeps a
  `last_assigned_index` updated under `select_for_update`. A lead counts as "responded" when its owner logs an
  outbound interaction or moves it past *New*. If not responded within `response_minutes` (default 30), it is
  reassigned to the next eligible user, both users are notified, and the change is recorded. The timer pauses
  outside each branch's working hours.
- **Rationale**: Covers FR-021 with a small rule table; pausing at night avoids reassigning every late WhatsApp
  lead.

## R11. Lead stages and manual score

- **Decision**: Stage `TextChoices`: NEW, CONTACTED, REQUIREMENT_COLLECTED, QUALIFIED, OFFER_SENT, FOLLOW_UP,
  WON, LOST. Any open stage can move to any other; WON/LOST close the lead; reopening is a Sales Manager action;
  LOST requires a reason. OFFER_SENT is set by hand (the price is shared by message or call). WON is set
  automatically when an invoice created from the lead is **confirmed**. Score is manual `HOT | WARM | COLD`
  with `score_source = MANUAL`, ready for AI scoring later.
- **Rationale**: Matches the PRD pipeline without quotations.

## R12. Duplicate detection

- **Decision**: Normalise phones to E.164 with `phonenumbers` (default region BD), emails to lower case,
  passport and NID numbers to upper case without spaces. Exactly one match and no conflict → link
  automatically; identifiers pointing to different customers → `DuplicateFlag` for staff; never merge
  automatically. Merging moves leads, travellers, documents, interactions, invoices and ledger lines to the
  survivor in one transaction and soft-deletes the other with a pointer.

## R13. Money, VAT, numbering and rounding

- **Decision**:
  - `DecimalField(max_digits=12, decimal_places=2)` everywhere; quantize with `ROUND_HALF_UP` at line level.
  - Display filter `{{ amount|bdt }}` → `৳1,50,000.00` (lakh grouping; `bdt:0` drops decimals on dashboards).
  - **VAT** (when enabled): snapshotted on the invoice at confirmation (`vat_rate_snapshot`). VAT is computed
    on the taxable amount of each line and of each reissue charge; a refund reverses VAT on the revenue it
    reverses. Invoices confirmed while VAT was off never get VAT later, even on reissue.
  - **Numbers**: gapless per branch and year via `core.DocumentSequence` locked with `select_for_update`:
    `INV-DHK-2026-00123` (invoice), `RCP-…` (customer receipt), `RFN-…` (refund note), `VPY-…` (vendor
    payment). Drafts have no number.
- **Rationale**: Constitution V; gapless numbers are expected by auditors; snapshots keep history stable.

## R14. Sales model: one invoice per booking, changes recorded on the line

- **Decision**: A booking is one `Invoice` with one or more `InvoiceLine`s. After confirmation, the invoice and
  its lines are **never edited**; every later change is a dated record attached to a line:
  `LineReissue` (adds a customer charge and a vendor cost) and `LineRefund` (reverses revenue and vendor cost,
  keeps a refund charge). Invoice totals are always *derived* and never stored (Constitution VIII, 3NF):
  `total = Σ line price − discounts + Σ reissue charges − Σ refund reversals + VAT`, computed by
  `Invoice.objects.with_totals()` (annotations, used by lists and filters) and `invoice.totals` (one invoice),
  so the invoice page shows one running picture of the booking with a history timeline per line. The only
  stored lifecycle field is `state` (DRAFT, CONFIRMED, CANCELLED); the displayed status is derived from it and
  the amounts:

  | Status | Rule |
  |---|---|
  | DRAFT | not confirmed |
  | CANCELLED | cancelled (FR-040c) |
  | REFUNDED | every line REFUNDED/CANCELLED and balance due = 0 |
  | PAID | balance due = 0 (and not REFUNDED) |
  | PARTIALLY_PAID | amount settled > 0 and balance due > 0 |
  | UNPAID | amount settled = 0 and balance due > 0 |

  `is_overdue` (derived) = `state = CONFIRMED and due_date < today and balance_due > 0`; the UI shows the badge
  "Overdue" in place of Unpaid/Partially Paid. The nightly job only notifies.

  Line status (derived from the line's reissues and refunds): CONFIRMED → REISSUED (after ≥ 1 reissue) →
  REFUND_PENDING (refund requested, awaiting approval) → REFUNDED; or CANCELLED with the invoice. A rejected
  refund stops counting, so the line returns to its previous status by itself.

  VAT is rounded once per line and per reissue charge in Python at confirmation / reissue and stored as a
  *snapshot* (`InvoiceLine.vat_amount`, `LineReissue.vat_amount`) because that exact amount is posted to the
  ledger; derived totals are then plain sums, identical on SQLite and PostgreSQL.
- **Rationale**: Staff and customers think in bookings, not accounting documents. Keeping reissues and refunds
  on the original line means no searching for linked documents, the customer always sees one balance, and
  profit per line is a simple sum. Immutable lines + dated change records keep the audit and ledger exact.
- **Alternatives considered**: credit notes and debit notes (accounting-correct but confusing for counter
  staff, and two extra document types); a new invoice for each reissue (splits one booking across invoices,
  harder to see the customer's balance and the ticket's history); editable confirmed invoices (breaks the
  ledger and audit).

## R15. Refund calculation and settlement

- **Decision**: A refund is requested on a line (or on all lines of an invoice at once) and needs
  `approve_refund`. Inputs: `vendor_refund_amount` (what the vendor returns; 0 for direct services; ≤ the
  line's current vendor cost) and `refund_charge` (what Musafir keeps; ≤ line current total). The system
  derives:

  ```text
  line_current_total  = price − discount + Σ reissue charges          (incl. VAT if VAT applied)
  revenue_reversed    = line_current_total − refund_charge
  paid_for_line       = payments allocated to the invoice, apportioned to lines oldest-first
  customer_refund     = max(paid_for_line − refund_charge, 0)
  customer_still_owes = max(refund_charge − paid_for_line, 0)          (invoice stays open for it)
  vendor_penalty      = line_current_vendor_cost − vendor_refund_amount
  line_profit_after   = refund_charge − vendor_penalty
  ```

  Spec example (US4-7): total 80,000, paid 80,000, cost 72,000, vendor returns 65,000, charge 10,000 →
  customer refund 70,000; vendor penalty 7,000; profit 3,000.

  On approval, one atomic service call: posts the reversal entry; moves the customer refund into **customer
  credit**; records the vendor refund as **pending** on the vendor ledger; marks the refund APPROVED, so the line's
  derived status becomes REFUNDED and the invoice's derived figures follow (nothing is recalculated or stored). Settlement afterwards:
  - **Customer**: "Pay out now" (method, paying account, reference → `CustomerRefundPayout`, refund note
    `RFN-…`) or "Keep as credit" (no further entry; credit is usable as a payment method on any later invoice).
  - **Vendor**: "Received" (method, receiving account, reference) or "Adjusted against balance" (reduces what
    Musafir owes that vendor). Pending vendor refunds appear in the vendor dues list (Story 5).
- **Rationale**: Exactly the two money flows staff described (money back from the vendor, money back to the
  customer), with the customer side not blocked by the vendor side (spec edge case).
- **Alternatives considered**: forcing staff to type the customer refund amount (error-prone; the system can
  derive it); requiring the vendor refund before paying the customer (rejected by the spec edge case).

## R16. Reissue calculation

- **Decision**: A reissue (`reissue_invoiceline`) records: new service details (full snapshot of the new
  `details` JSON — e.g. new date, flight, ticket number), `vendor_cost` (fare difference + vendor/airline
  penalty; 0 if none), `customer_charge` (fare difference + penalty + Musafir service charge), reason and
  date. The old details remain in the line's history. One atomic call posts the customer charge to the
  customer (plus VAT if the invoice has VAT) and the vendor cost to the vendor and saves the `LineReissue`; the line's derived status becomes REISSUED and
  the invoice's derived figures follow (a PAID invoice becomes PARTIALLY_PAID). Unlimited reissues per line; a later refund
  uses the latest totals (R15).
- **Rationale**: One small form; the two amounts the client named ("extra cost" to vendor and to customer) go
  to the right ledgers automatically.

## R17. Vendor ledger, payments and dues

- **Decision**: The vendor ledger is **not a separate table**: it is the journal lines on *Accounts Payable –
  Vendors* and *Vendor Refunds Receivable* that carry `vendor_id`, plus the opening balance — one indexed,
  paginated query with a running balance. Vendor balance (owed by Musafir) = AP credits − AP debits − pending
  vendor refunds. `VendorPayment` records method, paying account, reference, amount and optional allocations
  to specific invoice lines; unallocated payments are applied oldest-first **for display only** in the dues
  list, which lists unpaid vendor costs (oldest due date first) and pending vendor refunds. A vendor cost
  entered after confirmation ("vendor cost missing" → filled) posts then; changing an entered cost posts the
  difference and is audited. `vendor_cost_due_date` on a line (default: the line's travel date, editable)
  drives the 3-day due alert.
- **Rationale**: Deriving the vendor ledger from the journal guarantees SC-012 (balance = sum of entries) with
  no reconciliation code.
- **Alternatives considered**: a separate vendor-ledger table (two sources of truth); strict payment-to-line
  matching (extra work for vendor managers who often pay consolidators in round amounts).

## R18. Ledger core and posting rules

- **Decision**: `ledger.Account` (chart seeded with: Cash, Bank accounts, bKash, Nagad, Card clearing, Accounts
  Receivable, Customer Credit, Accounts Payable – Vendors, Vendor Refunds Receivable, Revenue per service type,
  Reissue & Refund Charge Income, Cost of Sales per service type, VAT Payable, Opening Balance Equity).
  `JournalEntry` + `JournalLine` (with optional `customer_id`, `vendor_id`, `invoice_line_id`); DB constraint:
  each line is debit xor credit; service check: Σ debit = Σ credit before commit. All posting happens inside
  the same transaction as the source event:

  | Event | Debit | Credit |
  |---|---|---|
  | Invoice confirmed | Accounts Receivable (customer) | Revenue per line service type; VAT Payable |
  | Vendor cost on a line (at confirm or later) | Cost of Sales (service type) | AP – Vendors (vendor) |
  | Reissue — customer charge | Accounts Receivable | Reissue & Refund Charge Income; VAT Payable |
  | Reissue — vendor cost | Cost of Sales | AP – Vendors (vendor) |
  | Customer payment | Cash/Bank/bKash/Nagad/Card clearing | Accounts Receivable (allocated); Customer Credit (excess) |
  | Payment using customer credit | Customer Credit | Accounts Receivable |
  | Refund approved — customer side | Revenue (revenue reversed, net of VAT); VAT Payable (its VAT) | Accounts Receivable |
  | Refund approved — move paid excess to credit | Accounts Receivable | Customer Credit (customer refund) |
  | Refund approved — vendor side | Vendor Refunds Receivable (vendor) | Cost of Sales |
  | Customer refund paid out | Customer Credit | Cash/Bank/bKash/Nagad/Card |
  | Vendor refund received | Cash/Bank/… | Vendor Refunds Receivable (vendor) |
  | Vendor refund adjusted against balance | AP – Vendors (vendor) | Vendor Refunds Receivable (vendor) |
  | Vendor payment | AP – Vendors (vendor) | Cash/Bank/bKash/Nagad/Card |
  | Invoice cancelled (unpaid) | reverse of the invoice entry | |
  | Vendor cost reversed on cancellation | AP – Vendors | Cost of Sales (cost − vendor cancellation charge) |
  | Customer opening balance (owes Musafir) | Accounts Receivable | Opening Balance Equity |
  | Customer opening balance (Musafir owes) | Opening Balance Equity | Customer Credit |
  | Vendor opening balance (Musafir owes) | Opening Balance Equity | AP – Vendors |
  | Vendor opening balance (vendor owes) | Vendor Refunds Receivable | Opening Balance Equity |

  Refund charges stay in the original revenue account (only the reversed part is debited), so revenue per
  service type stays truthful; "Reissue & Refund Charge Income" holds reissue charges.
- **Rationale**: FR-041/FR-049 — every money event posts automatically; P2 accounts module starts with complete
  books (SC-009). The customer ledger is AR + Customer Credit lines for that customer.

## R19. Invoice screen UX, printing and sharing

- **Decision**:
  - **One screen** (`/invoices/new/?customer=…` or from a lead): customer header (search or quick-add) →
    lines added from the **service list** (type-ahead; default price and vendor fill in) → per-line details
    form for the service type (ticket: PNR, ticket no., airline, route, travel date; visa: country, visa type;
    hotel: hotel, check-in/out, rooms; package/Umrah: package name, dates; other: free text) → traveller
    picker (from the customer's travellers) → price, discount; vendor + vendor cost for vendor services (cost
    visible only with `view_cost_price`) → totals panel (subtotal, discount, VAT, total; profit for allowed
    roles) updated live via `invoice-price` ([contracts/ajax.md](contracts/ajax.md)) → due date and optional
    instalments → three buttons: **Save as draft**, **Save and send**, **Save and receive payment** (opens an
    inline payment panel prefilled with the total; amount editable for part payment).
  - **Invoice detail page**: status badge, balance, payments, and each line as a card with its service status,
    history timeline (confirmed → reissued … → refunded) and action buttons **Reissue**, **Refund**, (and
    **Cancel invoice** when nothing is paid). Actions open small Bootstrap modals with the R15/R16 inputs and a
    live preview of the resulting amounts before saving.
  - Works without JS (plain formset POST with server-side pricing; reissue/refund are plain pages when JS is
    off); `modules/invoice.js` and `modules/line-actions.js` only add live totals and modals.
  - Printing: `sales/print/invoice.html` extends `base.html`, overrides its `shell` block (no sidebar/topbar)
    and adds `pages/print.css`; per-type detail rows; never shows vendor, cost or profit. Receipts and refund
    notes use the same templates family.
  - Templates and assets follow Constitution III: shared partials in `templates/includes/`, colours and spacing
    from `tokens.css`, no inline styles or scripts; `main.js` loads modules from `data-module` attributes and
    page data comes from `json_script`.
  - Sharing: signed, expiring link (`TimestampSigner`, 30 days) to a read-only page that is private for
    Principle IX (`noindex`, `X-Robots-Tag: noindex`, disallowed in `robots.txt`, never in a sitemap); sent by WhatsApp
    (template outside 24 h), SMS or email. No PDF engine in Release 1.
- **Rationale**: Counter sales, phone sales and pay-later all use the same short flow; the most common
  after-sale events (reissue, refund) are one click from where staff already are.
- **Alternatives considered**: separate POS screen (dropped by the client); wizard-style multi-page invoice
  (slower for repeat counter sales); WeasyPrint PDFs (deferred to P3 reports).

## R20. Localisation

- **Decision**: English only. `LANGUAGE_CODE = "en"`, `USE_I18N = True`, no `LocaleMiddleware`, no language
  switch, no Bangla catalogue. Strings are still wrapped in `{% translate %}`/`gettext` (Constitution III).
- **Alternatives considered**: removing translation wrappers (needs a constitution amendment).

## R21. Deployment, backups and availability

- **Decision**: docker-compose services `web` (Gunicorn), `worker`, `beat`, `db` (PostgreSQL 16), `redis`,
  `nginx`. Daily `pg_dump` + `media/documents/` archive to off-site object storage, kept 30 days;
  quarterly restore drill (SC-008). `/healthz` checks DB + Redis.

## R22. Testing approach

- **Decision**: tests live in each app's `tests/` package with its own `factories.py`; one root `conftest.py`; `time-machine` for clocks, `responses` for provider
  HTTP, Celery `task_always_eager` in tests, webhook tests with recorded Meta payloads and computed signatures.
  The spec's worked examples (US4-1…US4-8, US5 independent test) are fixed test cases with exact amounts.
  A ledger invariant test runs after every money-service test: trial balance = 0, customer and vendor balances
  equal their ledger sums. `sales`, `vendors`, `ledger` at 100% branch coverage.
