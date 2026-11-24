# Research: Musafir Travel Business OS — Release 1

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-11-24

Each entry records the decision, why it was chosen, and what else was considered. Every unknown from the
Technical Context is resolved here; no NEEDS CLARIFICATION items remain. R14–R19 came with the sales redesign (no quotations, no POS, no
inventory); R17, R18 and R23 were rewritten for simple accounting (no double-entry journal; expenses and
profit & loss in Release 1); R24 covers the repeat-service list (FR-029); R25 covers WhatsApp/Messenger
conversation sync and the Conversations inbox (FR-019a–FR-019h).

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
  | `messaging.process_inbound_event` | on webhook | FR-015, FR-019a |
  | `messaging.process_status_event` | on webhook | FR-019c |
  | `messaging.download_message_media` (retry ×5) | on inbound media | FR-019g |
  | `messaging.send_outbound_message` (retry ×5, exponential back-off) | on demand | FR-019, FR-019c, FR-028 |

- **Rationale**: Reminders and SLA checks need a scheduler; provider sends need retries; webhooks must return
  fast. Services stay HTTP- and Celery-free so they are unit-testable (Constitution II).
- **Alternatives considered**: cron + management commands (no retries, second scheduler); django-q2 / Huey
  (not in the constitution's stack); `django-celery-beat` (database-edited schedules not needed — YAGNI).

## R3. Roles and Module → Action → Data Level permissions

- **Decision**:
  - *Module → Action*: Django's built-in model permissions (`view/add/change/delete`) plus custom permissions
    on `auth.Group`: `view_cost_price` (vendor, vendor cost, profit), `view_identity_documents`,
    `approve_discount` (above the role limit), `reissue_invoiceline`, `request_refund`, `approve_refund`,
    `cancel_invoice`, `reset_password`, `view_profit_loss` (profit & loss statement),
    `view_unassigned_conversation` (pick up unassigned WhatsApp/Messenger chats — R25), `export_*`. Each `users.Role` is one-to-one with a Group; seed data
    creates the nine spec roles with sensible defaults (e.g. Sales Executive: request refund, reissue; Sales
    Manager and Accounts Officer: approve refund; Accounts Officer: expenses and `view_profit_loss`; Sales Manager and Customer Support:
    `view_unassigned_conversation`).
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
  `crm.services.ingest_inbound_message()` finds/creates the customer and open lead, finds/creates the
  `Conversation` and appends an `Interaction` to it (research R25). New channels are one class + one settings line (FR-015a). Channel secrets (access token, app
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
  - Staff replies in the Conversations inbox follow the same window: free text, images and files inside
    it; outside it WhatsApp offers only approved templates and Messenger refuses free text with
    `REPLY_WINDOW_CLOSED` (the reply box explains why and suggests a call or a WhatsApp template) — R25.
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
  automatically. Merging moves leads, travellers, documents, interactions, invoices, payments and opening balances to the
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
    payment), `EXP-…` (expense). Drafts have no number.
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
  *snapshot* (`InvoiceLine.vat_amount`, `LineReissue.vat_amount`) because that exact amount is what the customer was
  charged; derived totals are then plain sums, identical on SQLite and PostgreSQL.
- **Rationale**: Staff and customers think in bookings, not accounting documents. Keeping reissues and refunds
  on the original line means no searching for linked documents, the customer always sees one balance, and
  profit per line is a simple sum. Immutable lines + dated change records keep the audit, the customer and vendor ledgers and the profit & loss exact.
- **Alternatives considered**: credit notes and debit notes (accounting-correct but confusing for counter
  staff, and two extra document types); a new invoice for each reissue (splits one booking across invoices,
  harder to see the customer's balance and the ticket's history); editable confirmed invoices (breaks the
  ledgers, past profit & loss and audit).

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

  On approval, one atomic service call: snapshots the R15 amounts on the refund; moves the customer refund into **customer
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
  date. The old details remain in the line's history. One atomic call saves the `LineReissue` with the customer charge (plus VAT if the invoice has VAT) and the
  vendor cost, which the customer and vendor ledgers and the profit & loss then read; the line's derived status becomes REISSUED and
  the invoice's derived figures follow (a PAID invoice becomes PARTIALLY_PAID). Unlimited reissues per line; a later refund
  uses the latest totals (R15).
- **Rationale**: One small form; the two amounts the client named ("extra cost" to vendor and to customer) go
  to the right ledgers automatically.

## R17. Vendor ledger, payments and dues

- **Decision**: The vendor ledger is **not a table**: it is a date-ordered union of the source rows for that
  vendor, with a running balance (positive = Musafir owes the vendor):

  | Row | Amount | Date |
  |---|---|---|
  | Vendor opening balance | + amount (Musafir owes) / − amount (vendor owes) | as-of date |
  | Vendor cost on a confirmed line | + `vendor_cost` | invoice date |
  | Invoice cancelled | − (`vendor_cost` − `vendor_cancellation_charge`) per line | cancellation date |
  | Reissue vendor cost | + `LineReissue.vendor_cost` | reissue date |
  | Approved refund, vendor side | − `vendor_refund_amount` | approval date |
  | Vendor refund received as money | + amount (the vendor paid it back, so it no longer reduces what Musafir owes) | settled date |
  | Vendor refund adjusted against balance | no row (the approval row already reduced the balance) | — |
  | Vendor payment | − amount | paid date |

  `vendor_balance(vendor)` is the sum of those rows, computed with one `Sum` per source in a single query;
  pending vendor refunds (`vendor_refund_status = PENDING`) are listed separately. `VendorPayment` records
  method, paying money account, reference, amount and optional allocations to specific invoice lines;
  unallocated payments are applied oldest-first **for display only** in the dues list, which lists unpaid
  vendor costs (oldest due date first) and pending vendor refunds. A vendor cost entered after confirmation
  ("vendor cost missing" → filled) or corrected later simply changes the line's `vendor_cost`; the old value is
  in the audit trail. `vendor_cost_due_date` on a line (default: the line's travel date, editable) drives the
  3-day due alert.
- **Rationale**: Deriving the ledger from the rows that caused it guarantees SC-012 (balance = sum of entries)
  without a second copy of the money, and there is nothing to post or reconcile (client decision 2026-11-24).
- **Alternatives considered**: a separate vendor-ledger table or a double-entry journal (two sources of truth,
  more code; dropped at the client's request); strict payment-to-line matching (extra work for vendor managers
  who often pay consolidators in round amounts).

## R18. Customer balance and credit without a journal

- **Decision**: There is **no `ledger` app, chart of accounts or journal** (client decision 2026-11-24). The
  customer ledger is a date-ordered union of source rows with one running balance (positive = the customer
  owes Musafir, negative = Musafir owes the customer):

  | Row | Amount | Date |
  |---|---|---|
  | Customer opening balance | + amount (customer owes) / − amount (Musafir owes) | as-of date |
  | Invoice confirmed | + Σ line totals + VAT | invoice date |
  | Reissue customer charge | + charge + VAT | reissue date |
  | Refund approved | − (`revenue_reversed` + `vat_reversed`) | approval date |
  | Invoice cancelled | − invoice total at confirmation | cancellation date |
  | Payment received (cash, bank, bKash, Nagad, card) | − amount | received date |
  | Payment using customer credit | no row (money moves from credit to an invoice; the balance does not change) | — |
  | Customer refund paid out | + amount | paid date |

  Two derived figures come from the same rows:
  - `customer_balance(customer)` = sum of the rows above.
  - `customer_credit(customer)` = unallocated payment amounts + Σ approved refunds' `customer_refund_amount` +
    opening balance when Musafir owes − Σ `CUSTOMER_CREDIT` payments − Σ refund payouts (never below 0).

  Invoice totals and balances stay as in R14. Every money service still runs in one `transaction.atomic()`
  block with `select_for_update()` on the rows it changes and writes an audit entry; it simply has no journal
  to post.
- **Rationale**: Musafir wants "simple accounting": balances that staff can follow line by line, and a profit
  & loss built from sales, vendor costs and expenses (R23). Without a journal there is one source of truth per
  amount, so balances cannot drift and no `ledger_check` or trial balance is needed.
- **Alternatives considered**: keep a hidden double-entry journal under the screens (more models, posting rules
  and invariant tests for books nobody reads; the client chose to drop it); store running balances on the
  customer (a second copy that can drift — Constitution VIII).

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
  A balance invariant helper runs after every money-service test: each customer's and vendor's balance equals
  the sum of its ledger rows, and the branch profit & loss statements add up to the all-branches one. The
  spec's Story 6 independent test (net profit ৳5,000) is a fixed test case. `sales`, `vendors`, `finance` at
  100% branch coverage.

## R23. Expenses, expense report and profit & loss

- **Decision**: A new Release-1 app **`finance`** (the "Accounts" menu) holds `MoneyAccount`, `ExpenseCategory`
  and `Expense` ([data-model.md](data-model.md#finance)). Nothing else is stored: the expense report and the
  profit & loss statement are read-only queries in `finance/reports.py`, called through `finance.services`.
  - **Recording**: one short form (date, category, amount, paid from; optional payee, note, receipt, invoice
    line), mobile-first, numbered `EXP-{BRANCH}-{YEAR}-{00000}` through `core.DocumentSequence`. Receipts reuse
    the document upload validation (PDF/JPEG/PNG by magic bytes, ≤ 10 MB) and are stored privately under
    `media/receipts/`, served through a permission-checked view. Duplicate warning: same date, amount,
    category and payee (case-insensitive) among non-deleted expenses — a warning, not a block (`expense-duplicate-check`, [contracts/ajax.md](contracts/ajax.md)).
  - **Expense report** (`expense_report(start, end, filters)`): `Sum` grouped by category for the range and
    for the comparison range; `TruncMonth` totals for the last 12 months (works on SQLite and
    PostgreSQL); paginated detail rows.
  - **Comparison range** (`finance.reports.comparison_range(start, end)`, shared by both reports): when
    `start`/`end` cover exactly one calendar month, the previous calendar month (1–30 Nov → 1–31 Oct; 1–31 Mar
    → 1–28/29 Feb); otherwise the same number of days ending the day before `start`.
  - **Profit & loss** (`profit_and_loss(start, end, branch=None)`): each figure is one grouped `Sum` over its
    source rows, by the date in the table below, then combined in Python with `Decimal`:

    | Figure | Source rows (non-deleted) | Date used |
    |---|---|---|
    | Sales + | lines of invoices with `state = CONFIRMED`: `line_total` (excl. VAT), by `service_type` | `Invoice.issue_date` |
    | Sales + | `LineReissue.customer_charge` (excl. VAT) | `reissued_on` |
    | Sales − | approved `LineRefund.revenue_reversed` = line current total − refund charge (excl. VAT), regardless of how much the customer had paid | `approved_at` (Asia/Dhaka date) |
    | Vendor costs + | `vendor_cost` of those lines (null counts as 0 and raises the "vendor cost missing" warning) | `Invoice.issue_date` |
    | Vendor costs + | `vendor_cancellation_charge` on lines of `CANCELLED` invoices | `Invoice.cancelled_at` date |
    | Vendor costs + | `LineReissue.vendor_cost` | `reissued_on` |
    | Vendor costs − | approved `LineRefund.vendor_refund_amount` | `approved_at` date |
    | Expenses | `Expense.amount` by category | `Expense.spent_on` |
    | VAT note | Σ line and reissue `vat_amount` − Σ refund `vat_reversed` | as above |

    Gross profit = Sales − Vendor costs; Net profit = Gross profit − Expenses, labelled **Net loss** (shown as a
    positive amount) when the result is below zero; the CSV keeps the signed figure. A cancelled invoice drops out of
    sales and vendor costs entirely (only unpaid invoices can be cancelled, FR-040c), leaving just its
    cancellation charges on the cancellation date; refunds and reissues count in the month they happen, so the
    month of the original sale does not change (spec edge cases). Branch filter uses `Invoice.branch` and `Expense.branch`; the all-branches figure
    is the same query without the filter, so branches always add up (SC-009).
  - **Drill-down**: every figure links to `/accounts/profit-loss/rows/?figure=…&start=…&end=…` listing the same
    rows the sum used (the same queryset, so the list always adds up to the figure).
  - **Line profit** (FR-059): `InvoiceLine` profit annotation subtracts `Σ Expense.amount` of expenses linked to
    the line; the expense is counted only in Expenses on the P&L, never in Vendor costs.
  - **Exports**: print layout (extends `base.html`, overrides `shell`, `pages/print.css`) and CSV through the
    standard library `csv` module (UTF-8 with BOM so Excel opens ৳ correctly), with the filters written in the
    first rows. No PDF engine in Release 1 (R19).
  - **Permissions**: `finance.view_profit_loss` (seeded for Management/Owner and Accounts Officer) guards the
    P&L and its drill-down; model permissions on `Expense` guard recording, editing and the expense report;
    `RoleModuleScope(module=FINANCE)` applies the data level by `Expense.branch` / `Expense.recorded_by`.
- **Rationale**: It gives the owner the three things asked for — expense tracking, an expense report and a
  profit & loss — with three small tables and no posting rules. All figures come from rows that already exist,
  so they cannot disagree with the invoices and vendor ledgers.
- **Alternatives considered**: a double-entry journal with a chart of accounts (dropped by the client);
  storing monthly P&L snapshots (copies that drift when records are corrected; month-end printing covers
  record-keeping); expense approval workflow (not requested; audit trail plus permissions is enough).

## R24. Repeat-service list (FR-029)

- **Decision**: `sales.services.repeat_candidates(service_type, travel_month, user)` filters `InvoiceLine` rows
  on invoices with `state = CONFIRMED` (so cancelled invoices are out), `service_type` = the chosen type and
  `travel_date` inside the chosen calendar month, excludes lines with an approved refund, keeps the latest such
  line per customer (`Subquery` + `OuterRef` on the newest `travel_date`, portable to SQLite and PostgreSQL —
  no `DISTINCT ON`), and applies `Invoice.objects.visible_to(user)`. `customers.services.due_for_repeat` adds
  the owner and per-channel consent (no N+1: `select_related` on customer and owner, consent through one
  `prefetch_related`). The month defaults to the same month last year. An index on (`service_type`,
  `travel_date`) backs the filter ([data-model.md](data-model.md#invoiceline-a)). Each row offers "Add
  follow-up", which opens the normal follow-up form for that customer; no message is sent automatically
  (automatic customer reminders are out of scope).
- **Rationale**: The data is already on invoice lines; a read-only query answers the question without a new
  table or a stored "loyalty" flag that could drift.
- **Alternatives considered**: a stored repeat-due list refreshed nightly (a copy of derived data, against
  Constitution VIII); filtering on the lead's `travel_date` (leads are not bookings and may never convert);
  automatic repeat offers by WhatsApp (out of scope with the other automatic customer messages).

## R25. Conversation sync and the Conversations inbox (FR-019a–FR-019h)

- **Decision — storage**: a `messaging.Conversation` row per (channel account, contact id) — WhatsApp `wa_id`
  or Messenger PSID — linked to the customer. Every message is an `Interaction` with a `conversation` FK, so
  the inbox, the lead timeline and the customer timeline read the same rows (no copies). Internal notes are
  `Interaction(channel=NOTE, direction=INTERNAL)` on the conversation. Media is downloaded by a Celery task
  into a `MessageAttachment` (private file under `media/messages/`, served through a scoped view); it becomes a
  vault `CustomerDocument` only when staff click "Save to documents" (FR-019g), so chat photos do not flood the
  vault. Owner, last activity, unread count and reply-window end are **derived** (queryset annotations), not
  stored (Constitution VIII); per-user read state is one `ConversationRead(conversation, user, last_read_at)`
  row.
- **Decision — ownership**: the conversation's owner is the owner of the customer's open lead on that channel's
  conversation, else the customer's owner, so reassigning the lead moves the conversation (FR-019e). When no
  assignment rule gives an owner (strategy MANUAL or no rule matches), the new lead and customer are created
  with `owner = null` (*unassigned*); they are visible to users with the custom permission
  `messaging.view_unassigned_conversation` (seeded for Sales Manager and Customer Support), who "Take" or
  assign them from the inbox. `visible_to(user)` on `Conversation` follows the same own/team/branch/company
  rule as leads.
- **Decision — live updates**: short polling with a cursor, no WebSockets. `static/js/modules/inbox.js` calls
  `inbox-poll` every 15 s (list + unread badge in the sidebar) and `conversation-poll` every 5 s while a
  conversation is open, sending the last seen `Interaction.id`/`updated_at`; polling pauses when the tab is
  hidden (`visibilitychange`) and backs off to 60 s after errors. "Someone else is viewing/typing" uses a
  30-second key in Django's cache (Redis in production), refreshed by `conversation-presence`; no table.
  Without JavaScript the pages are plain and reload to see new messages.
- **Decision — sending**: replies go through `messaging.services.reply_in_conversation()`, which checks the
  window (FR-019d), creates the `Interaction(OUTBOUND, delivery_status=QUEUED)` first, then sends through the
  retried `send_outbound_message` task; the provider's message id is stored when the send returns, and later
  status callbacks (WhatsApp `statuses[]`; Messenger `delivery` and `read` watermarks, which mark every earlier
  outbound message) move it to SENT → DELIVERED → READ or FAILED with the error text. A failed reply can be
  retried from the conversation (same row, new attempt). Files are sent with `send_media` (image or document
  with optional caption). Free text outside the window is refused with `REPLY_WINDOW_CLOSED`; on WhatsApp the
  reply box switches to the approved templates.
- **Decision — completeness**: `InboundEvent.provider_message_id` stays unique (each message stored once);
  messages are ordered by the provider timestamp (`occurred_at`), not arrival time. Unsupported types (stickers,
  reactions, location, contacts, unknown) are stored with a label body ("Location shared"). Messenger
  `message_echoes` (replies typed in Meta Business Suite) are stored as `OUTBOUND` with `author = null` and the
  label "Sent outside the system"; WhatsApp messages typed on a phone are not delivered to the API and cannot be
  synced (spec Assumptions). Customer edits/deletes, when the channel reports them, set `edited_at` /
  `deleted_by_customer_at` and keep the original body. Staff cannot edit or delete conversation messages: no
  route exists and the service refuses it (the `Interaction` soft delete is used only for call/note entries
  made by mistake, and never for channel messages).
- **Decision — notifications**: a new inbound message notifies the owner (or the pick-up users when
  unassigned) once per conversation while it stays unread (`Notification.dedupe_key = "conv:<id>:<user>"`),
  not once per message.
- **Rationale**: One message table keeps the timeline and inbox consistent; derived owner and unread state
  cannot drift on reassignment. Polling meets the 1-minute target (SC-019) with ~50 staff at roughly
  50 × (1/15 + 1/5) ≈ 13 small requests per second at peak, served by indexed queries, and needs no ASGI
  server, channel layer or new dependency (Constitution VII).
- **Alternatives considered**: Django Channels + WebSockets (ASGI server, Redis channel layer and a second
  deployment path for a team of 50; can replace polling later behind the same JSON shapes); Server-Sent
  Events (each open stream holds a Gunicorn sync worker); a hosted shared-inbox SaaS (messages and customer
  data leave the system, extra cost); storing a `last_message_at`/`unread_count` on the conversation (faster
  sort but a copy that drifts; the `(conversation, occurred_at)` index makes the subquery cheap at this scale).
