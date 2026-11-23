# Implementation Plan: Musafir Travel Business Operating System — Release 1

**Branch**: `001-travel-business-os` | **Date**: 2026-11-23 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-travel-business-os/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Musafir Tours needs one platform that replaces spreadsheets and chat threads for sales, customers, operations,
vendors, accounts, HR and AI. Per the clarifications, **Release 1 delivers the P1 stories only**:

1. **Company setup and access control** (Story 1): company profile, branches, staff, roles with
   Module → Action → Data Level permissions, email + password sign-in with super-admin password reset,
   immutable audit trail,
   VAT on/off setting, English message templates.
2. **Lead capture and pipeline** (Story 2): WhatsApp and Messenger leads created automatically through
   pluggable channels, manual entry for everything else, Kanban + list pipeline, manual HOT/WARM/COLD score,
   rule-based/round-robin assignment with no-response reassignment, follow-ups with reminders.
3. **Customer 360** (Story 3): individual/family/corporate customers, travellers, private document vault with
   passport-expiry alerts, unified timeline, consent-aware reminders, opening balances, ledger balance.
4. **Quote, invoice and collect** (Story 4): multi-option quotations, one-click conversion to service-specific
   invoices, VAT when enabled, instalments and overdue flags, **manually recorded** payments with references,
   receipts, a counter (POS) screen, and inventory (group seats, allotments, packages) that can never oversell.

Technical approach: one Django 5.2 project, one app per domain under `apps/`, server-rendered Bootstrap 5.3
templates with vanilla JS, PostgreSQL 16, and Celery + Redis for scheduled reminders, SLA reassignment and
outbound messaging. Every invoice, payment and opening balance posts a balanced journal entry through a small
`ledger` core now, so the P2 accounts module starts with complete books instead of a backfill. Outside
services (WhatsApp, Messenger, SMS, email) sit behind one interface per kind with one class per provider.
P2/P3 modules get reserved app names and entity outlines so they slot in later without redesign.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: Django 5.2 LTS; django-environ; psycopg 3; Celery 5.5 + Redis 7 (scheduled and
background work); cryptography (Fernet encryption of passport/NID numbers and channel tokens); phonenumbers (phone normalisation for
duplicate matching); requests (provider HTTP calls). Front end: Bootstrap 5.3.8, Bootstrap Icons 1.13.1,
native HTML drag-and-drop (with a keyboard "Move to stage" menu) for the Kanban. See
[research.md](research.md) for each choice.

**Storage**: PostgreSQL 16 (SQLite only for local quick-start, without the audit trigger); uploaded documents in
`MEDIA_ROOT` outside the code tree as normal files, served only through a permission-checked view; Redis 7 as Celery broker.

**Testing**: pytest, pytest-django, factory_boy, coverage (≥80% overall, 100% branch on `sales`, `ledger`,
`inventory`), time-machine (frozen clocks for reminders/SLA), responses (HTTP mocks for providers).

**Target Platform**: Linux server — Docker + docker-compose for development; Gunicorn behind Nginx in
production; staff use modern desktop and mobile browsers (375 px and up).

**Project Type**: Server-rendered web application (single Django project) with inbound webhooks.

**Performance Goals**: common screens < 2 s (SC-007); customer search to full profile < 10 s end-to-end
(SC-004); inbound WhatsApp/Messenger message to lead < 1 min (SC-001); webhook acknowledged < 1 s.

**Constraints**: Asia/Dhaka time zone; BDT only (no foreign currency); no online payments or gateway;
English only (strings still wrapped for translation per Constitution III, but no Bangla catalogue ships);
email + password sign-in only, resets by super admin; identity data never logged; Meta 24-hour messaging
window (template messages outside it); 99.5% monthly availability with daily backups (SC-008).

**Scale/Scope**: ~50 staff users across up to 5 branches; ~3,000 leads and ~1,500 invoices per month; ~50,000
customers and ~150,000 documents after five years. Release 1 ≈ 45 screens across 11 apps.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Pre-research | Post-design |
|---|---|---|---|
| I. App-per-domain | One project, one `config/settings.py` driven by env vars; one app per domain under `apps/`; shared code in `apps/core/`; cross-app calls via `services.py` | PASS | PASS — 11 Release-1 apps, each with `services.py`; cross-app reads go through service functions (see [contracts/services.md](contracts/services.md)) |
| II. Fat models/services, thin views | Business rules in models/services; choices as `TextChoices` in `constants.py`; providers behind one interface each, called only from services; slow work isolated in services | PASS | PASS — state machines on models; posting, assignment, conversion, allocation in services; providers in `apps/messaging/providers/` |
| III. Server-rendered Bootstrap + vanilla JS | Three-level templates, components partials, Bootstrap first, ES6 modules, `fetch()` with CSRF and loading/empty/error states, 375 px, keyboard accessible, `{% translate %}`, pinned vendor assets | PASS | PASS — Kanban and POS use small ES modules; JSON endpoints are plain Django views (no DRF needed, see [contracts/ajax.md](contracts/ajax.md)) |
| IV. Test-first | pytest-django + factory_boy; coverage ≥80%, 100% branch on money/booking/payment; providers mocked | PASS | PASS — quickstart scenarios map to tests; `sales`, `ledger`, `inventory` at 100% branch |
| V. Data integrity & money | `TimeStampedModel` base; soft delete for business records; UUID PKs for externally visible records; `Decimal` 12,2; indexes on FKs/status/slug/is_active/created_at; `transaction.atomic()` for multi-step writes; no N+1; paginated lists; committed migrations | PASS | PASS — see [data-model.md](data-model.md); inventory uses row locks + check constraint; sequences are gapless per branch |
| VI. Security | env secrets + `.env.example`; every view states access rule and scopes lookups; forms + CSRF; upload validation; identity data restricted and never logged; `check --deploy` | PASS | PASS — data-level scoping in `visible_to(user)` querysets; Meta webhooks verify `X-Hub-Signature-256`; documents served only through an authorised view |
| VII. Simplicity & DRY | YAGNI; new dependencies justified; prefer built-ins; black/flake8/mypy, type hints, docstrings | PASS with justifications | PASS — Celery/Redis and the audit-table trigger are recorded in Complexity Tracking; Django auth groups/permissions reused for Module → Action |

No unjustified violations. Gate passed.

## Project Structure

### Documentation (this feature)

```text
specs/001-travel-business-os/
├── plan.md              # This file
├── research.md          # Phase 0 decisions
├── data-model.md        # Phase 1 entities, fields, states
├── quickstart.md        # Phase 1 run + validation guide
├── contracts/
│   ├── routes.md        # Page URLs, access rule and data level per route
│   ├── ajax.md          # JSON endpoints used by vanilla JS (Kanban, POS, search)
│   ├── webhooks.md      # Inbound WhatsApp / Messenger webhooks
│   ├── providers.md     # Outbound provider interfaces (WhatsApp, Messenger, SMS, email)
│   └── services.md      # Cross-app service functions (the only way apps talk to each other)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 output (/speckit-tasks — not created here)
```

### Source Code (repository root)

```text
config/
├── settings.py          # the only settings module; all differences via env vars
├── urls.py
├── celery.py            # Celery app + beat schedule
├── wsgi.py
└── asgi.py

apps/
├── core/                # TimeStampedModel, SoftDeleteModel, UUIDModel, constants, money (bdt filter,
│                        # Decimal helpers), encryption (EncryptedTextField,
│                        # keyed hash), DocumentSequence, permission mixins, template tags
├── users/               # custom User, Role, RoleModuleScope, StaffProfile (branch, reports_to),
│                        # sign-in, own password change, super-admin password reset
├── company/             # CompanyProfile (singleton), Branch, CompanySettings (VAT, windows, SLAs),
│                        # MessageTemplate (English)
├── audit/               # AuditEntry (append-only), record() service, AuditedModel mixin
├── customers/           # Customer, Traveller, CustomerDocument (private files), Consent, DuplicateFlag
├── crm/                 # Lead, LeadStageChange, FollowUp, AssignmentRule, LossReason
├── messaging/           # ChannelAccount, Conversation, Interaction (timeline), OutboundMessage,
│   └── providers/       # base.py interfaces + whatsapp_cloud.py, messenger.py, sms_*.py, email.py, console.py
├── vendors/             # Vendor (directory, minimal in R1), VendorPurchase → inventory
├── inventory/           # InventoryItem, InventoryMovement (row-locked stock)
├── sales/               # Quotation(+Option, Line), Invoice(+Line, Instalment), Payment, PaymentAllocation,
│                        # Receipt, CreditNote, OpeningBalance, POS views
└── ledger/              # Account (chart), JournalEntry, JournalLine; posting service used by sales

# Reserved for later releases (not created in Release 1):
#   operations/ (P2 cases, checklists, tasks, calendar, visa mailbox)
#   finance/    (P2 refunds, bank & wallets, reconciliation, expenses, assets, statements, period close)
#   vendors/    (P2 extends: vendor ledger, payables ageing, performance, opening balances)
#   reports/ (P3)  hr/ (P3)  investments/ (P3, incl. read-only investor portal)  ai/ (P3)

templates/
├── base.html
├── layouts/             # app_shell.html (sidebar + topbar), auth.html, print.html, public_share.html
├── components/          # cards, tables, modals, form fields, pagination, alerts, empty states, money
└── <app>/<page>.html

static/
├── css/                 # app.css (minimal), print.css
├── js/                  # modules: csrf.js, kanban.js, pos.js, search.js, timeline.js, formset.js
└── vendor/              # bootstrap-5.3.8, bootstrap-icons-1.13.1

requirements/{base,development,production}.txt
tests/                   # mirrors apps/: tests/<app>/test_models.py, test_services.py, test_views.py …
docker-compose.yml, Dockerfile, .env.example, pyproject.toml (black, flake8 via setup.cfg, mypy, pytest)
```

**Structure Decision**: Single Django project (`config/` + `apps/`), as required by Constitution Principle I.
The custom user app is named `users` (not `accounts`) so that "Accounts" stays unambiguous for the finance
module. Release 1 creates 11 apps; later-release apps are reserved by name only. Tests live in a top-level
`tests/` tree mirroring `apps/` so app packages stay small.

## Release 1 scope map

| Spec item | Release 1 | Notes |
|---|---|---|
| FR-001–FR-008 (access, security, audit, consent) | Yes | Vendor credentials (FR-006 part) arrive with FR-011 in P2 |
| FR-009, FR-014, FR-014a (company profile, templates, VAT) | Yes | |
| FR-010, FR-011, FR-012, FR-013 (visa mail, credentials, checklists, knowledge base) | No | P2 (operations) / P3 (AI) |
| FR-015–FR-023 (CRM) | Yes | Auto channels: WhatsApp + Messenger only |
| FR-024–FR-029 (customers) incl. FR-026a | Yes | Visa-status reminders wait for operations (P2) |
| FR-030, FR-031 (vendor directory, purchases → inventory) | Minimal | Only what inventory needs |
| FR-032–FR-034, FR-032a (vendor ledger, payables, performance, opening balance) | No | P2 |
| FR-035–FR-042, FR-038a (sales) | Yes | FR-043 corporate monthly billing → P2 with operations |
| FR-049 (automatic double-entry posting) | Core only | Posting for invoices, payments, credit notes, opening balances, vendor purchases |
| FR-050–FR-059 (rest of accounts) | No | P2 |
| FR-060–FR-082 except FR-079, FR-081, FR-082 | No | FR-079 (English only), FR-081 (mobile), FR-082 (config-driven) apply now |

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Celery + Redis added in Release 1 | Spec needs scheduled work (follow-up reminders, overdue flags, passport-expiry and payment reminders, no-response lead reassignment every few minutes) and retried outbound WhatsApp/SMS sends; webhooks must be acknowledged in < 1 s | Cron + management commands: no retries/back-off for provider failures, no per-message async from webhooks, and a second scheduling system to migrate later; the constitution already names Celery for this case |
| Raw SQL in one migration: PostgreSQL trigger that rejects `UPDATE`/`DELETE` on the audit table | FR-005 requires audit entries that no user can edit or delete, including through the admin or a bug | Application-only checks can be bypassed by any ORM `update()`/`delete()`; the SQL is static (no parameters, no user input) |
| Third-party packages `cryptography`, `phonenumbers` | FR-006 encryption of passport/NID numbers; FR-018 duplicate matching needs reliable phone normalisation (local `01…`, `+880…`, foreign numbers) | Django has no encryption primitive; hand-written phone parsing would miss foreign formats used by expatriate customers |
