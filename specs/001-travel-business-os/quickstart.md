# Quickstart & Validation Guide: Musafir Travel Business OS — Release 1

How to run Release 1 locally and prove each P1 story works end to end. Entities are described in
[data-model.md](data-model.md); routes and endpoints in [contracts/](contracts/). This is a validation guide,
not implementation instructions.

## Prerequisites

- Docker and docker-compose
- A copy of `.env.example` saved as `.env` (development defaults: console SMS/email/WhatsApp providers,
  `DEBUG=True`, generated `SECRET_KEY`, `FIELD_ENCRYPTION_KEYS`, `LOOKUP_HASH_KEY`)
- For live channel testing only: a Meta developer app with a WhatsApp test number and a test Facebook Page,
  plus a public HTTPS tunnel to `/webhooks/…`

## Setup

```bash
cp .env.example .env
```

```bash
docker compose up -d --build
```

```bash
docker compose exec web python manage.py migrate
```

```bash
docker compose exec web python manage.py seed_release1 --demo
```

`seed_release1` loads the nine roles with their module scopes, the chart of accounts, loss reasons, default
English message templates, and with `--demo` two branches (DHK, CTG), one user per role, a sales team of three
executives under one manager, one airline consolidator and a 20-seat DAC–JED group-ticket purchase. Demo
passwords are written to `.env.demo` (not committed).

Open `http://localhost:8000/` and sign in.

## Quality gates (must all pass)

```bash
docker compose exec web pytest --cov --cov-report=term-missing
```

```bash
docker compose exec web sh -c "black --check . && flake8 && mypy . && python manage.py makemigrations --check --dry-run"
```

Expected: tests green, overall coverage ≥ 80%, `apps/sales`, `apps/ledger`, `apps/inventory` at 100% branch
coverage, no missing migrations.

## Validation scenarios

Each scenario lists the spec acceptance scenario it proves. Run them as the named demo user.

### Story 1 — Company setup and access control

| # | Steps | Expected | Spec |
|---|---|---|---|
| 1.1 | Sign in as **sales.exec1** | Only Leads, Follow-ups, Customers, Quotations, Invoices, Payments, POS in the menu; lead list shows only own leads | US1-1 |
| 1.2 | Sign in as **sales.manager** → Leads | Leads of exec1–3 visible, none from CTG team | US1-2 |
| 1.3 | As **owner** (super admin) reset **sales.exec1**'s password; sign in as exec1 with old, then new password | Old password refused, new one works; audit shows PASSWORD_RESET with no password; there is no "forgot password" link on the sign-in page | US1-3, FR-004 |
| 1.3b | Enter a wrong password 10 times for one email | 11th attempt locked for 15 minutes, even with the right password | FR-004 |
| 1.3c | As exec1 open `/settings/users/<id>/reset-password/` | 403 / not in menu — only the super admin can reset | FR-004 |
| 1.4 | As exec1 open an issued invoice | No cost or profit shown anywhere (page, print, share link) | US1-4 |
| 1.5 | Edit a customer phone, then as **owner** open Settings → Audit | Entry with user, time, old and new phone | US1-5 |
| 1.6 | Print any invoice | Logo, branch address, trade licence, IATA/ATAB on the document | US1-6 |
| 1.7 | In a DB shell try to update an audit row | Refused by the database | FR-005 |
| 1.8 | As exec1 open another executive's lead URL directly | 404 | FR-002 |

### Story 2 — Leads

| # | Steps | Expected | Spec |
|---|---|---|---|
| 2.1 | Post the recorded WhatsApp fixture to the webhook: `python manage.py simulate_inbound whatsapp --from +8801711000001 --text "Umrah package for 2 in March"` | New lead, source WhatsApp, owner assigned, message on timeline; within 1 min | US2-1, SC-001 |
| 2.2 | Repeat 2.1 with the same message id | No second lead or interaction | webhooks.md |
| 2.3 | Send a POST with a wrong signature | 403, nothing stored | webhooks.md |
| 2.4 | Create round-robin rule for VISA (exec1–3); add three VISA leads | Assigned exec1, exec2, exec3 | US2-2 |
| 2.5 | Leave a new lead untouched; advance clock past 30 working minutes (`time-machine` test or `python manage.py run_sla_check --now "…"`) | Reassigned to next user; both notified; change in lead history | US2-3 |
| 2.6 | Drag a lead to Lost without reason (and via keyboard menu) | Refused with "Select a loss reason" | US2-4 |
| 2.7 | Add a manual lead with a phone that belongs to an existing customer | Linked to that customer, no new customer | US2-5 |
| 2.8 | Lead whose phone matches customer A and passport matches customer B | Duplicate flag created, nothing merged | Edge case |
| 2.9 | Schedule a follow-up for now + 1 min; let it pass | Shown overdue, alert in notifications | US2-6 |
| 2.10 | Set a lead's score to HOT | Shown on board and list; filter by HOT works | US2-7 |
| 2.11 | Send "STOP" from the same WhatsApp number | Consent withdrawn; no lead created | Edge case |

### Story 3 — Customer 360

| # | Steps | Expected | Spec |
|---|---|---|---|
| 3.1 | Create a FAMILY customer with two travellers; upload a passport (PDF) | File saved under `MEDIA_ROOT/documents/`; not reachable by a public URL; opens only via the app for authorised roles | FR-006, US3 |
| 3.2 | Issue a VISA, an AIR_TICKET and a HAJJ_UMRAH invoice to that customer; open profile | All three in service history with status | US3-1 |
| 3.3 | Invoice ৳50,000, record ৳30,000 | Balance due ৳20,000 on profile | US3-2 |
| 3.4 | Set a passport expiry to 5 months from today; run `passport_expiry_alerts` | Owner alerted | US3-3 |
| 3.5 | Reply on WhatsApp, log a call and a note | All on one timeline in time order with channel and author | US3-4 |
| 3.6 | Customer with WhatsApp consent and instalment due in 3 days; run payment reminders | Template message sent (console provider shows it); without consent → `SKIPPED_NO_CONSENT` | US3-5, FR-008 |
| 3.7 | As **support** open the profile | Documents tab hidden / document URL 404 unless role has `view_identity_documents` | US3-6 |
| 3.8 | Create a customer with an old due of ৳12,000 (opening balance) and record ৳12,000 against it | First ledger line is the opening balance; then settled | FR-026a |
| 3.9 | Search by passport number | Customer found; passport not shown in results | ajax.md |

### Story 4 — Quote, invoice and collect

| # | Steps | Expected | Spec |
|---|---|---|---|
| 4.1 | Quotation with options A and B; send; accept B; convert | Draft invoice with B's lines, markup, service charge; lead → Quotation Sent then Won on issue | US4-1 |
| 4.2 | Convert a quotation whose validity date has passed | Refused: "Quotation expired — re-issue or confirm prices" | US4-2 |
| 4.3 | Print a VISA and an AIR_TICKET invoice | Different service layouts, company branding | US4-3 |
| 4.4 | ৳80,000 invoice with two instalments; pass the first due date; run `flag_overdue_invoices` | Invoice overdue; owner and customer reminded | US4-4 |
| 4.5 | Record ৳20,000 bKash with transaction ID | Balance down ৳20,000; receipt issued and shareable; same ID again → duplicate warning | US4-5, edge case |
| 4.6 | VAT on at 15% → issue ৳10,000 invoice; VAT off → issue another | First shows VAT line ৳1,500 (total ৳11,500); second has no VAT line; first unchanged after toggling | US4-6, FR-014a |
| 4.7 | POS: sell 2 of the 20 DAC–JED seats | Available shows 18 (demo purchase 20) | US4-7 |
| 4.8 | Two browser sessions sell the last seat simultaneously (automated by the concurrency test) | Exactly one succeeds; the other gets "no longer available" | SC-012 |
| 4.9 | Pay ৳5,000 more than the balance | Extra kept as customer credit on the ledger | Edge case |
| 4.10 | Cancel an issued invoice via credit note | Invoice cancelled, seats restored, reversing journal entry; invoice not deletable | Edge case |
| 4.11 | After 4.1–4.10, check ledger trial balance (`python manage.py ledger_check`) | Total debits = total credits; every invoice/payment has a journal entry | SC-009 |
| 4.12 | Discount above the executive's limit | Refused unless user has `apply_discount_over_limit` | FR-036 |

### Cross-cutting

| # | Check | Expected |
|---|---|---|
| X.1 | Browse all screens and print an invoice | English only; no language switch; money shown as ৳1,50,000.00 |
| X.2 | Open every Release-1 page at 375 px width | No horizontal scroll; all actions reachable by keyboard |
| X.3 | `python manage.py check --deploy` with production env | No warnings |
| X.4 | Grep logs after the run for demo passport/NID numbers | No matches |
| X.5 | Main screens with demo data (lead list, profile, invoice) | Load under 2 s |
