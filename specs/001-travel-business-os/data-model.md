# Data Model: Musafir Travel Business OS — Release 1

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions (Constitution V):

- Every model inherits `core.TimeStampedModel` (`created_at` indexed, `updated_at`), directly or through
  `SoftDeleteModel` (`deleted_at`, `deleted_by`; default manager hides deleted rows, `all_objects` shows them)
  and/or `UUIDModel` (UUID primary key).
- **UUID** = externally visible (appears in URLs or shared links). **SD** = soft-deleted. **A** = audited
  (`AuditedModel` mixin writes field diffs).
- Money: `Decimal(12,2)`, BDT only. All FKs, `status`, `slug`, `is_active` and `created_at` are indexed.
- `owner` + `branch` on business records drive the data-level filter `visible_to(user)` (research R3).
- Choices live in each app's `constants.py` as `TextChoices`.

---

## core

### DocumentSequence
| Field | Type | Rules |
|---|---|---|
| doc_type | choice: QUOTATION, INVOICE, RECEIPT, CREDIT_NOTE, PAYMENT | |
| branch | FK company.Branch | |
| year | int | |
| last_number | int ≥ 0 | locked with `select_for_update` when issuing |

Unique (`doc_type`, `branch`, `year`). Number format `{PREFIX}-{BRANCH_CODE}-{YEAR}-{00000}`.

---

## users

### User (custom `AUTH_USER_MODEL`, A)
| Field | Type | Rules |
|---|---|---|
| email | email, unique | sign-in identifier |
| full_name | str(150) | |
| mobile | str (E.164), null | contact only |
| password | Django hashed password | set by the user or reset by the super admin; never logged or audited |
| role | FK Role | required for staff; investors arrive in P3 |
| is_active | bool | deactivation blocked while user owns open leads/follow-ups (spec edge case) |

### Role (A)
| Field | Type | Rules |
|---|---|---|
| name | str, unique | seeded: the nine spec roles |
| group | OneToOne auth.Group | holds Module → Action permissions |
| discount_limit_percent | Decimal(5,2) | max discount without `apply_discount_over_limit` |
| is_system | bool | seeded roles cannot be deleted |

### RoleModuleScope
| Field | Type | Rules |
|---|---|---|
| role | FK Role | |
| module | choice: CRM, CUSTOMERS, SALES, INVENTORY, VENDORS, SETTINGS, USERS, AUDIT (later: OPERATIONS, FINANCE, HR, …) | |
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
name, logo, trade_licence_no, iata_code, atab_no, head-office address, phone, email, website.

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
| payment_reminder_days | int | 3 (before due) |
| quotation_default_validity_days | int | 7 |

### MessageTemplate (A)
| Field | Type | Rules |
|---|---|---|
| key | choice: PAYMENT_DUE, PAYMENT_OVERDUE, PASSPORT_EXPIRY, TRAVEL_DATE, BIRTHDAY, ANNIVERSARY, RECEIPT, QUOTATION, INVOICE, FOLLOW_UP | |
| channel | choice: WHATSAPP, SMS, EMAIL | |
| subject | str, null | email only |
| body | text with `{placeholders}` | placeholders validated against the key's allowed list |
| whatsapp_template_name | str, null | required for WHATSAPP (Meta-approved template) |
| is_active | bool | |

Unique (`key`, `channel`). English only.

---

## audit

### AuditEntry (append-only; DB trigger rejects UPDATE/DELETE)
| Field | Type |
|---|---|
| actor | FK User, null (system jobs) |
| action | CREATE, UPDATE, DELETE, RESTORE, APPROVE, SIGN_IN, SIGN_IN_FAILED, SIGN_OUT, PASSWORD_RESET (by super admin), PASSWORD_CHANGED (by user), EXPORT, MERGE |
| content_type, object_id | generic target (object_id as text for UUID/int) |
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
| primary_phone | str E.164, null | indexed; normalised |
| email | str, null | lower-cased, indexed |
| messenger_psid | str, null | page-scoped id for Messenger-only contacts |
| whatsapp_id | str, null | |
| address, city, country | | |
| date_of_birth, anniversary | date, null | for greetings (individuals) |
| corporate_contact_person, corporate_billing_email | null | corporate only |
| owner | FK User | data level |
| branch | FK Branch | |
| merged_into | FK self, null | set when merged |
| notes | text | |

### Traveller (SD, A)
| Field | Type | Rules |
|---|---|---|
| customer | FK Customer | a FAMILY/CORPORATE customer has many; an INDIVIDUAL has one (self) |
| full_name (as in passport), gender, date_of_birth | | |
| passport_number | EncryptedText, null | |
| passport_number_hash | str, indexed | keyed hash for duplicate matching |
| passport_issue_date, passport_expiry_date | date, null | expiry indexed for alerts |
| nationality | country code | |
| nid_number | EncryptedText, null | + `nid_number_hash` |
| relation | SELF, SPOUSE, CHILD, PARENT, EMPLOYEE, OTHER | |

### CustomerDocument (UUID, SD, A)
| Field | Type | Rules |
|---|---|---|
| customer | FK Customer | |
| traveller | FK Traveller, null | |
| doc_type | PASSPORT, PHOTO, NID, BANK_STATEMENT, VISA, OTHER | |
| file | normal file in private storage (`MEDIA_ROOT/documents/`, UUID name) | PDF/JPEG/PNG by magic bytes, ≤ 10 MB; not encrypted |
| original_name, content_type, size_bytes | | |
| expiry_date | date, null | |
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

---

## crm

### Lead (UUID, SD, A)
| Field | Type | Rules |
|---|---|---|
| customer | FK Customer, null | linked by duplicate matching (R12) |
| contact_name, contact_phone, contact_email | | captured before a customer exists |
| source | WHATSAPP, MESSENGER, PHONE, WALK_IN, WEBSITE, INSTAGRAM, EMAIL, REFERRAL, OTHER | WHATSAPP/MESSENGER are automatic in R1 |
| referral_by / campaign_tag | str, null | |
| service | AIR_TICKET, VISA, TOUR, HOTEL, HAJJ_UMRAH, MEDICAL, STUDY, CORPORATE | |
| destination, travel_date, travellers_count, budget | null | requirement details |
| stage | see state machine | indexed |
| score | HOT, WARM, COLD, null | |
| score_source | MANUAL (AI later) | |
| owner | FK User | |
| branch | FK Branch | |
| assigned_at, first_response_at | datetime | SLA timer |
| loss_reason | FK LossReason, null | required when stage = LOST |
| loss_note | text | |
| closed_at | datetime, null | |

**Stage state machine**

```text
NEW ⇄ CONTACTED ⇄ REQUIREMENT_COLLECTED ⇄ QUALIFIED ⇄ QUOTATION_SENT ⇄ FOLLOW_UP
          (any open stage may move to any other open stage)
any open stage ──► WON   (automatic when an invoice is issued from this lead's quotation, or manual)
any open stage ──► LOST  (requires loss_reason)
WON / LOST ──► previous open stage   (reopen: Sales Manager or above only)
```

Automatic moves: quotation sent → QUOTATION_SENT; invoice issued → WON. First outbound interaction or move past
NEW sets `first_response_at`.

**Rule**: at most one open lead per (customer, service); a new inbound message for an existing open lead appends
to it (spec edge case).

### LeadStageChange
lead, from_stage, to_stage, changed_by (null = system), reason (e.g. `REASSIGNED`, `AUTO_QUOTATION_SENT`),
previous_owner, new_owner.

### LossReason (A)
name, is_active, sort_order. Seeded: price, chose competitor, no response, plan cancelled, visa
ineligible, other.

### AssignmentRule (A)
| Field | Type | Rules |
|---|---|---|
| name, priority | str, int | lowest priority number wins |
| service, branch | null = any | match criteria |
| strategy | MANUAL, ROUND_ROBIN, FIXED_USER | |
| pool | M2M User | eligible, active users |
| last_assigned_index | int | locked when used |
| response_minutes | int, null | overrides company default |
| is_active | bool | |

### FollowUp (SD, A)
| Field | Type | Rules |
|---|---|---|
| lead | FK Lead, null | one of lead/customer required |
| customer | FK Customer, null | |
| assigned_to | FK User | |
| due_at | datetime | indexed |
| channel | CALL, WHATSAPP, MESSENGER, EMAIL, MEETING | |
| note | text | |
| status | PENDING, DONE, CANCELLED | indexed |
| is_overdue | bool | set by scheduler; cleared when done |
| reminded_at, completed_at | datetime, null | |
| outcome | text | |

---

## messaging

### ChannelAccount (A)
channel (WHATSAPP, MESSENGER, SMS, EMAIL), display_name, external_id (phone-number id / page id), branch (null =
all), credentials (EncryptedText JSON: access token etc.), is_active.

### InboundEvent
channel_account, provider_message_id (**unique** → idempotent retries), raw_payload (JSON, identity data not
logged), received_at, processed_at, status (PENDING, PROCESSED, FAILED), error.

### Interaction (SD)
| Field | Type | Rules |
|---|---|---|
| customer | FK Customer, null | |
| lead | FK Lead, null | |
| channel | WHATSAPP, MESSENGER, SMS, EMAIL, CALL, NOTE, SYSTEM | |
| direction | INBOUND, OUTBOUND, INTERNAL | |
| author | FK User, null | null = customer or system |
| body | text | |
| attachments | JSON list of document refs | |
| provider_message_id | str, null | |
| delivery_status | QUEUED, SENT, DELIVERED, READ, FAILED, null | |
| occurred_at | datetime, indexed | timeline order |

### OutboundMessage
customer, template (FK MessageTemplate, null for free-form replies), channel, rendered_body,
context_object (generic FK: invoice, follow-up …), status (QUEUED, SENT, FAILED, SKIPPED_NO_CONSENT,
SKIPPED_OUTSIDE_WINDOW), attempts, last_error, sent_at, fallback_of (FK self, SMS fallback for a failed
WhatsApp). Unique (`template`, `customer`, `context_object`, `scheduled_for`) prevents duplicate reminders.

---

## vendors (minimal in Release 1)

### Vendor (SD, A)
name, vendor_type (AIRLINE, CONSOLIDATOR, HOTEL, TRANSPORT, VISA_PARTNER, HOSPITAL, UNIVERSITY, UMRAH_AGENT,
TOUR_OPERATOR), contact person, phone, email, address, is_active. *(P2 adds ledger, credentials, commission,
issue log, opening balance.)*

### VendorPurchase (UUID, SD, A)
vendor, purchase_date, reference, item_kind (GROUP_SEATS, HOTEL_ALLOTMENT, PACKAGE), description, service,
quantity (>0), unit_cost (Decimal), total_cost, travel_date / valid_until, branch, created_by. Saving posts a
journal entry and creates one `InventoryItem` (single transaction).

---

## inventory

### InventoryItem (SD, A)
| Field | Type | Rules |
|---|---|---|
| purchase | OneToOne VendorPurchase | |
| title | str | e.g. "DAC–JED 12 Mar, SV 805, group 20" |
| service | service choice | |
| unit_cost | Decimal | hidden without `view_cost_price` |
| suggested_price | Decimal | |
| quantity_total | int > 0 | |
| quantity_available | int ≥ 0 | **CheckConstraint ≥ 0**; changed only by `inventory.services` under row lock |
| valid_until | date, null | expired items cannot be sold |
| branch | FK Branch | |

### InventoryMovement
item, quantity (signed: −sale, +cancel/adjust), reason (SALE, CANCEL, ADJUSTMENT), invoice_line (FK, null),
by_user.

---

## sales

### Quotation (UUID, SD, A)
| Field | Type | Rules |
|---|---|---|
| number | str, null until sent; unique | `QT-…` |
| customer | FK Customer | |
| lead | FK Lead, null | |
| service | service choice | |
| valid_until | date | default today + settings validity |
| status | DRAFT, SENT, ACCEPTED, CONVERTED, EXPIRED, SUPERSEDED, CANCELLED | |
| accepted_option | FK QuotationOption, null | |
| supersedes | FK self, null | re-issue chain |
| owner, branch | | |
| notes, terms | text | |

**States**: `DRAFT → SENT → ACCEPTED → CONVERTED`; `SENT → EXPIRED` (by date, evaluated on read and nightly);
`SENT/EXPIRED → SUPERSEDED` (re-issue creates a new quotation); any non-converted → `CANCELLED`. Converting an
EXPIRED quotation is refused; staff must re-issue or confirm prices (spec edge case).

### QuotationOption
quotation, label ("Option A"), title, sort_order, subtotal / discount / total (computed).

### QuotationLine
option, description, service, details (JSON, per-service form), quantity, unit_price, unit_cost (hidden),
markup, service_charge, inventory_item (FK, null), line_total.

### Invoice (UUID, SD — only DRAFT may be soft-deleted, A)
| Field | Type | Rules |
|---|---|---|
| number | str, null until issued; unique | `INV-…` |
| service | service choice | selects print layout |
| customer | FK Customer | |
| quotation | FK Quotation, null | |
| lead | FK Lead, null | |
| issue_date, due_date | date | |
| status | DRAFT, ISSUED, PARTIALLY_PAID, PAID, CANCELLED | indexed |
| is_overdue | bool, indexed | set nightly; cleared when paid |
| subtotal, discount_amount | Decimal | |
| vat_enabled_snapshot, vat_rate_snapshot, vat_amount | bool, Decimal, Decimal | frozen at issue (FR-014a) |
| total, amount_paid, balance_due | Decimal | balance = total − paid − credits; ≥ 0 |
| owner, branch, issued_by | | |
| share_token_issued_at | datetime, null | signed share link |

**States**: `DRAFT → ISSUED` (number assigned, inventory decremented, journal posted — one transaction);
`ISSUED ⇄ PARTIALLY_PAID → PAID` by payment allocations; `ISSUED/PARTIALLY_PAID → CANCELLED` only through a
full `CreditNote`. Issued invoices are never deleted or edited; corrections use credit notes.

### InvoiceLine
invoice, service, description, details (JSON validated per service: e.g. AIR_TICKET {pnr, ticket_no,
passenger, route, airline, travel_date}; VISA {country, visa_type, traveller}; HOTEL {hotel, check_in,
check_out, rooms}; …), traveller (FK, null), travel_date (null, indexed — travel reminders), quantity,
unit_price, unit_cost (hidden), markup, service_charge, discount, line_total, inventory_item (FK, null).

### Instalment
invoice, due_date (indexed), amount, amount_paid, status (DUE, PAID, OVERDUE). Sum of instalments = invoice
total (validated on issue). An invoice with no instalment plan has one implicit instalment = total on
`due_date`.

### Payment (UUID, SD for mistakes only before reconciliation in P2, A)
| Field | Type | Rules |
|---|---|---|
| number | `PAY-…` | |
| customer | FK Customer | |
| amount | Decimal > 0 | |
| received_on | date | |
| method | CASH, BANK_TRANSFER, BKASH, NAGAD, CARD | manual only (clarification Q5) |
| receiving_account | FK ledger.Account | must be a cash/bank/wallet account |
| reference | str | required for BANK_TRANSFER, BKASH, NAGAD, CARD; duplicate (method, reference) warns |
| received_by, branch | | |
| unallocated_amount | Decimal ≥ 0 | kept as customer credit (overpayment edge case) |

### PaymentAllocation
payment, invoice, instalment (null), amount (> 0). Sum ≤ payment amount; per invoice ≤ balance due.

### Receipt (UUID)
number (`RCP-…`), payment (OneToOne), issued_at, shared_via (list), share_token_issued_at.

### CreditNote (UUID, A)
number (`CN-…`), invoice, reason, amount, lines (JSON snapshot), restores_inventory (bool), approved_by
(requires `approve_creditnote`).

### OpeningBalance (UUID, A)
party_type (CUSTOMER; VENDOR in P2), customer (FK), direction (RECEIVABLE = customer owes Musafir;
PAYABLE = Musafir owes customer), amount, as_of_date, note, created_by. One per customer. Shows as the first
ledger line and is collectable like an invoice due (FR-026a) — it is allocatable by `PaymentAllocation`.

---

## ledger (core in Release 1)

### Account (A)
code (unique), name, account_type (ASSET, LIABILITY, EQUITY, INCOME, EXPENSE), parent (FK self),
is_cash_like (bool — eligible as payment receiving account), is_system, is_active.

### JournalEntry (UUID, A)
number, date, branch, source (generic FK: invoice, payment, credit note, vendor purchase, opening balance),
memo, posted_by (null = system), is_reversal, reverses (FK self, null).

### JournalLine
entry, account, debit, credit, customer (FK, null — receivable sub-ledger), vendor (FK, null).
DB constraint: exactly one of debit/credit > 0, the other 0. Service rule: Σ debit = Σ credit per entry.

**Customer ledger** (FR-026, CRM-08) = Journal lines on Accounts Receivable + Customer Advances filtered by
customer, plus the opening balance — one query, paginated.

---

## Later-release entities (outline only — not built in Release 1)

| App | Entities |
|---|---|
| operations (P2) | ServiceCase (per confirmed invoice line, service-line stages), ChecklistTemplate/Item, CaseDocumentCheck, Task, CalendarEvent, VisaMailbox + LinkedEmail, CorporateTravelRequest, VendorCredential (encrypted, view log) |
| vendors (P2 extension) | Vendor ledger view, Payable, VendorOpeningBalance, CommissionTerm, VendorIssue |
| finance (P2) | Refund (request → approval → vendor refund → payout), BankStatementLine + Match, CashBook views, Expense, FixedAsset + DepreciationRun, FiscalPeriod (close), statement builders |
| reports (P3) | report definitions + export jobs (Excel/PDF) |
| hr (P3) | Employee (extends StaffProfile), AttendanceRecord, BiometricDevice, LeaveType/Balance/Request, SalaryStructure, Advance, CommissionRule, PayrollRun, Payslip, SalesTarget |
| investments (P3) | Investor (+ read-only portal user), Investment, ProfitDistribution, Loan, LoanInstalment |
| ai (P3) | KnowledgeArticle, AIConversation, Handover, InsightAlert, NextBestAction; automatic lead score (`score_source = AI`) |
