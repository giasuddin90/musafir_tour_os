# Implementation Plan: Musafir Travel Business Operating System — Release 1

**Branch**: `001-travel-business-os` | **Date**: 2026-11-24 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-travel-business-os/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Musafir Tours needs one platform that replaces spreadsheets and chat threads for sales, customers, operations,
vendors, accounts, HR and AI. Per the clarifications, **Release 1 delivers the P1 stories (1–6)**:

1. **Company setup and access control** (Story 1): company profile, branches, staff, roles with
   Module → Action → Data Level permissions, email + password sign-in with super-admin password reset,
   immutable audit trail, VAT on/off setting, English message templates.
2. **Lead capture and pipeline** (Story 2): WhatsApp and Messenger leads created automatically through
   pluggable channels, manual entry for everything else, Kanban + list pipeline (… → Offer Sent → … → Won/Lost),
   manual HOT/WARM/COLD score, rule-based/round-robin assignment with no-response reassignment, follow-ups,
   and a **Conversations inbox**: every WhatsApp/Messenger message (text, media, delivery status) synced into
   the database, live-updating list with unread counts and filters, reply from the dashboard (text, file or
   approved template) within the 24-hour window, internal notes, "Save to documents" (FR-019a–FR-019h,
   research R25).
3. **Customer 360** (Story 3): individual/family/corporate customers, travellers, private document vault with
   passport-expiry alerts, unified timeline, consent-aware birthday/anniversary greetings, opening balances, ledger balance,
   and a repeat-service list (customers who travelled with a service in a chosen month last year, FR-029).
4. **Simple service invoicing** (Story 4): one invoice per booking built from a service list; each line is a
   **direct service** or a **vendor service** (vendor + vendor cost); "Save as draft / Save and send / Save
   and receive payment"; automatic invoice statuses and per-line service statuses; **reissue** and
   **refund** done on the invoice line (vendor side and customer side); cancellation of unpaid invoices;
   manual payments, receipts, refund notes, customer credit; VAT when enabled. No quotations, POS or inventory.
5. **Vendor dues** (Story 5): vendor directory, vendor ledger filled automatically from invoice lines,
   reissues, cancellations and refunds; vendor payments; vendor refunds received or adjusted; opening
   balances; vendor dues list with due-date alerts.
6. **Simple accounting** (Story 6): expense tracking (category, amount, paid-from money account, optional
   receipt and booking link), an expense report, and a profit & loss statement (sales − vendor costs −
   expenses) for any period and branch, with drill-down, print and CSV. No chart of accounts, journals,
   double-entry, reconciliation, balance sheet, cash flow, fixed assets or period close (clarified 2026-11-24).

Technical approach: one Django 5.2 project (package `core/`), one top-level app per domain, server-rendered
Bootstrap 5.3 templates with modular CSS and vanilla ES modules, a schema that runs on SQLite and PostgreSQL 16,
and Celery + Redis for scheduled staff alerts, greetings, SLA reassignment and
outbound messaging. The Conversations inbox updates by short polling of small JSON endpoints (no WebSockets,
research R25). There is **no journal**: every money figure is derived from the rows staff create. The
customer ledger and the vendor ledger are date-ordered views of their source rows (invoices, reissues,
refunds, cancellations, payments, opening balances), and the profit & loss is grouped sums of invoice lines,
reissues, refunds and expenses, so nothing can drift and nothing needs posting (SC-009, SC-012; research
R17, R18, R23). Outside services (WhatsApp, Messenger, SMS, email) sit behind
one interface per kind. P2/P3 modules get reserved app names and entity outlines.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: Django 5.2 LTS; django-environ; psycopg 3; Celery 5.5 + Redis 7 (scheduled and
background work); phonenumbers (phone normalisation for duplicate matching); requests (provider HTTP calls).
Front end: Bootstrap 5.3.8, Bootstrap Icons 1.13.1, native HTML drag-and-drop (with a keyboard "Move to stage"
menu) for the Kanban, small ES modules for the invoice screen. See [research.md](research.md).

**Storage**: SQLite (local development and the default test run) and PostgreSQL 16 (production and CI). The
code MUST run on both (Constitution VIII): no PostgreSQL-only fields or lookups, the audit trigger is installed
for both engines, and invoice totals are sums of stored 2-decimal amounts, so no rounding happens in SQL.
Uploaded documents live in `media/documents/` (git-ignored) as normal files, served only through a
permission-checked view; Redis 7 as Celery broker.

**Testing**: pytest, pytest-django, factory_boy, coverage (≥80% overall, 100% branch on `sales`, `vendors`,
`finance`), time-machine (frozen clocks for follow-up reminders, alerts, greetings, SLA, overdue), responses (HTTP mocks for providers).

**Target Platform**: Linux server — Docker + docker-compose for development; Gunicorn behind Nginx in
production; staff use modern desktop and mobile browsers (375 px and up).

**Project Type**: Server-rendered web application (single Django project) with inbound webhooks.

**Performance Goals**: common screens < 2 s (SC-007); customer search to full profile < 10 s (SC-004);
invoice with two lines + payment < 3 min of user time (SC-005), reissue/refund < 2 min (SC-006); live invoice
totals recalculated < 300 ms per change; inbound WhatsApp/Messenger message to lead and conversation < 1 min
(SC-001, SC-019); open conversation to reply sent < 30 s of user time and reply delivered < 1 min inside the
window (SC-020); inbox poll responses < 200 ms; webhook acknowledged < 1 s.

**Constraints**: Asia/Dhaka time zone; BDT only (no foreign currency); no online payments or gateway; no
quotations, POS or inventory; English only (strings still wrapped for translation per Constitution III, but
no Bangla catalogue ships); email + password sign-in only, resets by super admin; identity data never logged;
Meta 24-hour messaging window (template messages outside it, for automated messages and staff replies);
WhatsApp messages typed on a phone outside the system cannot be synced; 99.5% monthly availability with daily backups
(SC-008).

**Scale/Scope**: ~50 staff users across up to 5 branches; ~3,000 leads and ~1,500 invoices (~3,000 lines) per
month; ~200 vendors; ~500 expenses per month; ~60,000 WhatsApp/Messenger messages per month; ~50,000 customers and ~150,000 documents after five years.
Release 1 ≈ 54 screens across
10 apps (9 domain apps + `core`).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design. Checked against constitution v1.2.0 (Principles I–IX).*

| Principle | Gate | Pre-research | Post-design |
|---|---|---|---|
| I. App-per-domain | Layout `manage.py` + `core/` + top-level apps + `templates/` + `static/` + `media/`; one `core/settings.py` reading env through `core/env.py`; shared code in `core/`; each app owns `models`, `views`, `forms`, `urls`, `services`, `tests/`; cross-app calls via `services.py` | PASS | PASS — 10 Release-1 apps, each with `services.py`; `sales` reaches vendors only through `vendors.services`, and `finance` reads sales and vendor figures only through `sales.services` / `vendors.services` (see [contracts/services.md](contracts/services.md)) |
| II. Fat models/services, thin views | Business rules in models/services; choices as `TextChoices` in `constants.py`; providers behind one interface each, called only from services; slow work isolated in services | PASS | PASS — invoice/line status rules on models; confirm, reissue, refund, cancel, payment allocation, expenses and the P&L queries in services; providers in `messaging/providers/` |
| III. Server-rendered Bootstrap, modular CSS, vanilla JS | Every page extends `base.html`; partials in `templates/includes/`; `{% static %}`/`{% url %}`; tokens in `tokens.css`, CSS split `tokens`/`base`/`components`/`layout`/`pages/*`; no inline styles, ID selectors or `!important`; JS = `main.js` + `modules/` + `utils/`, enhancement only, no inline scripts or handlers; `fetch()` via `utils/api.js` with CSRF and loading/empty/error states; 375 px; keyboard; `{% translate %}`; pinned vendor assets | PASS | PASS — no layout templates: auth, print and share pages extend `base.html` and override its `shell` block; invoice screen is a Django formset enhanced by `modules/invoice.js` (live totals via [contracts/ajax.md](contracts/ajax.md)) and works without JS; the Kanban has a plain "Move to stage" form behind the drag-and-drop; `main.js` loads modules from `data-module` attributes; no DRF |
| IV. Test-first | pytest-django + factory_boy; coverage ≥80%, 100% branch on money/booking/payment; providers mocked | PASS | PASS — every quickstart scenario maps to a test; `sales`, `vendors`, `finance` at 100% branch; worked examples from the spec used as fixed test cases |
| V. Data integrity & money | `TimeStampedModel` base; soft delete for business records; UUID PKs for externally visible records; `Decimal` 12,2; paginated lists | PASS | PASS — see [data-model.md](data-model.md); confirmed invoices are immutable except through reissue/refund/cancel records; gapless numbers per branch; payments, vendor payments and refund payouts are never deleted at all (`delete()` refused), which is stricter than soft delete and keeps every posted payment (FR-007) |
| VI. Security | env secrets + `.env.example`; every view states access rule and scopes lookups; forms + CSRF; upload validation; identity data restricted and never logged; `check --deploy` | PASS | PASS — data-level scoping in `visible_to(user)`; cost/profit hidden without `view_cost_price`; refund approval needs `approve_refund`; channel secrets in env; Meta webhooks verify `X-Hub-Signature-256`; conversations scoped by `visible_to(user)` with unassigned ones behind `view_unassigned_conversation`; chat media private and served by a scoped view |
| VII. Simplicity & DRY | YAGNI; new dependencies justified; prefer built-ins; black/flake8/mypy, type hints, docstrings | PASS with justifications | PASS — quotation, POS and inventory removed; reissue/refund are records on the line instead of extra documents; no double-entry journal — balances and profit are derived from source rows; Celery/Redis, audit trigger and `phonenumbers` recorded in Complexity Tracking; live inbox by polling, not WebSockets (R25) |
| VIII. Relational database design | 3NF (copies only as commented snapshots); real FKs; deliberate `on_delete` + `related_name`; DB constraints; right types; blank text instead of null; indexes only where queried; `atomic()` + `select_for_update()`/`F()`; separate, reversible data migrations; runs on SQLite and PostgreSQL | PASS | PASS — invoice and line totals, statuses, overdue flags and unallocated amounts are derived by queryset annotations, not stored; snapshots (VAT rate, posted VAT and refund amounts, prices) are commented; PNR and ticket number are indexed columns, not JSON; (`service_type`, `travel_date`) is indexed for the FR-029 repeat list (research R24); attachments are an M2M; conventions and constraints in [data-model.md](data-model.md); every money event is one atomic service call; no stored balances or P&L snapshots |
| IX. SEO & AEO | Public pages server-rendered with `SEO` metadata, JSON-LD, sitemap, `robots.txt`, `llms.txt`; private pages `noindex` and out of the sitemap; `docs/SEO.md` current | PASS | PASS — Release 1 has **no public marketing pages**: every page is staff-only or a private signed link. All responses send `X-Robots-Tag: noindex` (core middleware, media included), `base.html` renders `noindex`, `robots.txt` disallows everything, no sitemap or `llms.txt` yet; `docs/SEO.md` records this. The `pages` app with `pages/seo.py` arrives with the first public page |

No unjustified violations. Gate passed.

## Project Structure

### Documentation (this feature)

```text
specs/001-travel-business-os/
├── plan.md              # This file
├── research.md          # Phase 0 decisions
├── data-model.md        # Phase 1 entities, fields, states, derived balances and P&L
├── quickstart.md        # Phase 1 run + validation guide
├── contracts/
│   ├── routes.md        # Page URLs, access rule and data level per route
│   ├── ajax.md          # JSON endpoints used by vanilla JS (Kanban, invoice screen, search, inbox polling)
│   ├── webhooks.md      # Inbound WhatsApp / Messenger webhooks
│   ├── providers.md     # Outbound provider interfaces (WhatsApp, Messenger, SMS, email)
│   └── services.md      # Cross-app service functions (the only way apps talk to each other)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 output (/speckit-tasks — not created here)
```

### Source Code (repository root)

Layout fixed by Constitution Principle I:

```text
manage.py
conftest.py              # shared pytest fixtures (db, frozen time, console providers forced)
core/                    # the Django project package + shared code (listed in INSTALLED_APPS)
├── settings.py          # the only settings module; all differences via env vars
├── env.py               # the one place environment variables are read (django-environ)
├── urls.py
├── celery.py            # Celery app + beat schedule
├── wsgi.py
├── asgi.py
├── models.py            # TimeStampedModel, SoftDeleteModel, UUIDModel, DocumentSequence, Notification
├── constants.py         # shared TextChoices (ServiceType, PaymentMethod, DataLevel, Module)
├── money.py             # Decimal helpers (quantize, ROUND_HALF_UP)
├── querysets.py, mixins.py, exceptions.py, logging.py, middleware.py (X-Robots-Tag: noindex)
├── templatetags/        # money (bdt filter), menu
├── views.py, views_api.py   # /healthz, robots.txt, notifications JSON
└── tests/

users/                   # custom User, Role, RoleModuleScope, StaffProfile (branch, reports_to),
                         # sign-in, own password change, super-admin password reset
company/                 # CompanyProfile (singleton), Branch, CompanySettings (VAT, windows, SLAs),
                         # MessageTemplate (English)
audit/                   # AuditEntry (append-only), record() service, AuditedModel mixin
customers/               # Customer, Traveller, CustomerDocument (private files), Consent, DuplicateFlag,
                         # CustomerOpeningBalance
crm/                     # Lead, LeadStageChange, FollowUp, AssignmentRule, LossReason
messaging/               # ChannelAccount, InboundEvent, Conversation, ConversationRead, Interaction (timeline +
│                        # conversation messages), MessageAttachment, OutboundMessage; Conversations inbox
└── providers/           # base.py interfaces + whatsapp_cloud.py, messenger.py, sms.py, email.py, console.py
vendors/                 # Vendor, VendorOpeningBalance, VendorPayment (+ allocations), vendor ledger and dues
                         # views (derived from source rows), vendor refund settlement
sales/                   # ServiceItem (service list), Invoice, InvoiceLine, LineReissue, LineRefund,
                         # Instalment, Payment (+ allocations), Receipt, CustomerRefundPayout, invoice screen
finance/                 # "Accounts" menu: MoneyAccount, ExpenseCategory, Expense (+ receipt); expense report and
                         # profit & loss queries (reports.py), print + CSV; no chart of accounts or journal
# every app: apps.py, models.py, constants.py, services.py, forms.py, views.py, urls.py, admin.py,
#            tasks.py (if scheduled work), migrations/, tests/ (factories.py, test_models.py,
#            test_services.py, test_views.py …)

# Reserved for later releases (not created in Release 1):
#   operations/ (P2 cases, checklists, tasks, calendar, visa mailbox, corporate monthly billing)
#   reports/ (P3, incl. vendor performance, customer statement, refund report)  hr/ (P3)  investments/ (P3, read-only investor portal)  ai/ (P3)
#   pages/   (with the first public page: seo.py, sitemaps.py, robots.txt / llms.txt views — Principle IX)

templates/
├── base.html            # the only base; `shell` block = sidebar + topbar (auth, print, share pages override it)
├── includes/            # sidebar, topbar, notifications bell, company_header, card, table, modal, form_field,
│                        # pagination, alert, empty_state, money, status_badge (invoice + line), history_timeline
└── <app>/<page>.html    # e.g. sales/invoice_form.html, sales/print/invoice.html, sales/public/invoice.html

static/
├── css/                 # tokens.css (:root variables, Bootstrap --bs-* overrides), base.css, components.css,
│   └── pages/           # layout.css, then only when needed: pages/kanban.css, pages/invoice.css, pages/print.css,
│                        # pages/inbox.css
├── js/
│   ├── main.js          # entry (<script type="module">); loads modules named in data-module attributes
│   ├── modules/         # kanban.js, invoice.js, line-actions.js, search.js, timeline.js, notifications.js,
│   │                    # inbox.js (polling, reply box, presence)
│   └── utils/           # api.js (fetchJSON with CSRF, loading/empty/error states), dom.js
├── img/
└── vendor/              # bootstrap-5.3.8, bootstrap-icons-1.13.1

media/                   # MEDIA_ROOT, git-ignored; documents/ (private customer files), messages/ (chat media)
docs/                    # SEO.md (Principle IX), operations.md
requirements/{base,development,production}.txt
.env  .env.example
docker-compose.yml, Dockerfile, pyproject.toml (black, flake8 via setup.cfg, mypy, pytest)
```

**Structure Decision**: Single Django project whose package is `core/`, with one top-level app per domain, as
required by Constitution Principle I (v1.2.0). The custom user app is named `users` (not `accounts`) so that
"Accounts" stays unambiguous for the finance module. Release 1 creates 9 domain apps plus the shared `core`;
the earlier `inventory` app is dropped and quotation/POS code never exists. Tests live in each app's `tests/`
package; the only shared test file is the root `conftest.py`.

## Release 1 scope map

| Spec item | Release 1 | Notes |
|---|---|---|
| FR-001–FR-008 (access, security, audit, consent) | Yes | Vendor-credential encryption (FR-006 part) arrives with FR-011 in P2 |
| FR-009, FR-014, FR-014a (company profile, templates, VAT) | Yes | |
| FR-010–FR-013 (visa mail, credentials, checklists, knowledge base) | No | P2 (operations) / P3 (AI) |
| FR-015–FR-023 (CRM) | Yes | Auto channels: WhatsApp + Messenger only |
| FR-019a–FR-019h (conversation sync, inbox, reply from dashboard) | Yes | WhatsApp + Messenger; added 2026-11-24 (research R25) |
| FR-024–FR-029 incl. FR-026a (customers) | Yes | FR-028 is greetings only; automatic customer reminders (payment due, missing documents, travel date, visa status) are out of scope (clarified 2026-11-24) |
| FR-030, FR-032, FR-032a, FR-032b, FR-033 (vendors) | Yes | FR-031 removed; FR-034 vendor performance → P3 reports |
| FR-035–FR-042 incl. FR-038a, FR-039a, FR-040a–c (sales) | Yes | FR-043 corporate monthly billing → P2 |
| FR-049, FR-054, FR-055, FR-055a, FR-055b, FR-057, FR-059, FR-059a (simple accounting) | Yes | Story 6: money accounts, expenses, expense report, profit & loss; no journal |
| FR-050, FR-053, FR-056, FR-058 | — | Removed 2026-11-24 (manual journals, reconciliation, fixed assets, period close) |
| FR-051, FR-052 (customer statement, refund report) | No | P3 reports (Story 8) |
| FR-060–FR-078 | No | P3 |
| FR-079–FR-082 | Yes | English only, BDT only, mobile-usable, configuration-driven |

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Celery + Redis added in Release 1 | Spec needs scheduled work (follow-up reminders, invoice overdue alerts, vendor-due alerts, passport-expiry alerts, birthday/anniversary greetings, no-response lead reassignment every few minutes) and retried outbound WhatsApp/SMS sends; webhooks must be acknowledged in < 1 s | Cron + management commands: no retries/back-off for provider failures, no per-message async from webhooks, and a second scheduling system to migrate later; the constitution already names Celery for this case |
| Raw SQL in one migration: a trigger that rejects `UPDATE`/`DELETE` on the audit table, one version per engine (PostgreSQL function + trigger; SQLite `RAISE(ABORT)` trigger), chosen by `schema_editor.connection.vendor`; reversible (drops the trigger) | FR-005 requires audit entries that no user can edit or delete, including through the admin or a bug; Constitution VIII requires the same behaviour on SQLite and PostgreSQL | Application-only checks can be bypassed by any ORM `update()`/`delete()`; the SQL is static (no parameters, no user input) |
| Generic relations (`ContentType` FK + `object_id`) on `AuditEntry.target` and `OutboundMessage.context_object` | Each row may point at any of a dozen models (invoice, payment, refund, follow-up …); Constitution VIII asks for real foreign keys | One nullable FK per possible target would mean a dozen mostly-empty columns per table and a migration for every new model; `content_type` is still a real FK (`PROTECT`) and `(content_type, object_id)` is indexed |
| Third-party package `phonenumbers` | FR-018 duplicate matching needs reliable phone normalisation (local `01…`, `+880…`, foreign numbers) | Hand-written phone parsing would miss foreign formats used by expatriate customers |
| Third-party package `requests` | Provider HTTP calls (Meta Graph API, SMS gateway) with timeouts | `urllib` needs hand-written multipart uploads and error handling for media sends |
| Dev-only packages `time-machine`, `responses`, `pytest-cov` | Frozen clocks for SLA/reminder/overdue tests; HTTP mocks so tests never call a real provider (Constitution IV); coverage gates run inside pytest | `unittest.mock` on `timezone.now` misses database defaults; hand-rolled HTTP fakes duplicate `responses`; running `coverage` separately complicates the gate script |
