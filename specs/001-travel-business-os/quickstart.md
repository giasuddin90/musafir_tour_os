# Quickstart & Validation Guide: Musafir Travel Business OS — Release 1

How to run Release 1 locally and prove each P1 story works end to end. Entities are described in
[data-model.md](data-model.md); routes and endpoints in [contracts/](contracts/). This is a validation guide,
not implementation instructions.

## Prerequisites

- Docker and docker-compose
- A copy of `.env.example` saved as `.env` (development defaults: console SMS/email/WhatsApp providers,
  `DEBUG=True`, generated `SECRET_KEY`; channel secrets such as `WA_MAIN_ACCESS_TOKEN` only for live tests)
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

`seed_release1` loads the nine roles with their module scopes, the expense categories, loss reasons, default
English message templates, and with `--demo` two branches (DHK, CTG), one user per role, a sales team of three
executives under one manager, a vendor manager and an accounts officer, a service list (air ticket, visa
processing fee, hotel, Umrah package, tour package), vendors **ABC Consolidator** and **Al-Safa Travels**, money
accounts **Cash – Dhaka office**, **Cash – Chattogram office**, **City Bank current** and **bKash merchant**,
and customer **Rahman Family** with two travellers. Demo passwords are written to `.env.demo` (not committed).

Open `http://localhost:8000/` and sign in.

## Quality gates (must all pass)

```bash
docker compose exec web pytest --cov --cov-report=term-missing
```

The suite runs against PostgreSQL above and must also pass on SQLite (Constitution VIII):

```bash
docker compose exec -e DATABASE_URL=sqlite:////tmp/musafir-test.sqlite3 web pytest
```

```bash
docker compose exec web sh -c "black --check . && flake8 && mypy . && python manage.py makemigrations --check --dry-run"
```

Expected: tests green, overall coverage ≥ 80%, `sales`, `vendors`, `finance` at 100% branch
coverage, no missing migrations.

## Validation scenarios

Each scenario lists the spec acceptance scenario it proves. Run them as the named demo user.

### Story 1 — Company setup and access control

| # | Steps | Expected | Spec |
|---|---|---|---|
| 1.1 | Sign in as **sales.exec1** | Only Leads, Follow-ups, Customers, Invoices, Payments, Refunds in the menu (no Vendors, no Accounts); lead list shows only own leads | US1-1 |
| 1.2 | Sign in as **sales.manager** → Leads | Leads of exec1–3 visible, none from CTG team | US1-2 |
| 1.3 | As **owner** (super admin) reset **sales.exec1**'s password; sign in as exec1 with old, then new password | Old password refused, new one works; audit shows PASSWORD_RESET with no password; there is no "forgot password" link on the sign-in page | US1-3, FR-004 |
| 1.3b | Enter a wrong password 10 times for one email | 11th attempt locked for 15 minutes, even with the right password | FR-004 |
| 1.3c | As exec1 open `/settings/users/<id>/reset-password/` | 403 / not in menu — only the super admin can reset | FR-004 |
| 1.4 | As exec1 open a confirmed invoice | No cost or profit shown anywhere (page, print, share link) | US1-4 |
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
| 2.12 | As **exec1** (owner from 2.1) open **Inbox** | The 2.1 conversation is at the top, unread 1, channel WhatsApp, lead stage New; sidebar badge shows the unread total | US2-8, FR-019b |
| 2.13 | Keep the conversation open; `simulate_inbound whatsapp --from +8801711000001 --text "We are 2 adults"` then `--image passport.jpg` | Both appear in order within 5–15 s without reloading; the image is viewable; nothing added to the document vault yet | US2-8, SC-019 |
| 2.14 | Type "Assalamu alaikum, here are the packages" and send | Customer gets it (console provider log); message shows exec1's name, status Queued → Sent; `simulate_inbound … --status delivered` then `--status read` → ticks move to Delivered, Read; lead `first_response_at` set | US2-9, FR-019c |
| 2.15 | Send a PDF from the reply box | Sent as a document; shown in the conversation and on the customer timeline | FR-019c |
| 2.16 | Freeze time 25 h after the customer's last message; open the conversation and try free text | Reply box says the window closed; free text refused `REPLY_WINDOW_CLOSED`; approved WhatsApp templates offered and one sends; repeat on a Messenger conversation → explanation, no template | US2-10, FR-019d |
| 2.17 | Sign in as **exec2**, **sales manager** and **owner**; open Inbox | exec2 sees none of exec1's chats (detail URL 404); manager sees the team's; owner sees all; filters channel/unread/mine/stage and search by phone and message text work | US2-11, FR-019e |
| 2.18 | Reassign the 2.1 lead from exec1 to exec2 | exec2 now sees the conversation with full history; exec1 does not | US2-12 |
| 2.19 | On the PDF from the customer, choose "Save to documents" → type Bank statement | Document in the customer's vault linked to the message; a second save is refused (needs US3) | US2-13, FR-019g |
| 2.20 | Add an internal note in the conversation; try to edit or delete any message | Note marked Internal and not sent to the customer; no edit/delete option and no route for it | FR-019h |
| 2.21 | Edge cases: send the 2.13 message again (same id); send one with `--sent-at` 2 min earlier; `--status failed` on a reply; `simulate_inbound messenger --echo`; a new Messenger contact with a MANUAL rule | Stored once; shown in sender-time order; reply shows Failed with the reason, sender alerted, Retry works; echo shown as "Sent outside the system"; new contact unassigned and visible only to manager/support, who can Take it (second Take → "already assigned") | Spec edge cases |

### Story 3 — Customer 360

| # | Steps | Expected | Spec |
|---|---|---|---|
| 3.1 | Create a FAMILY customer with two travellers; upload a passport (PDF) | File saved under `media/documents/`; not reachable by a public URL; opens only via the app for authorised roles | FR-006, US3 |
| 3.2 | Confirm invoices with a VISA, an AIR_TICKET and a HAJJ_UMRAH line for that customer; open profile | All three in service history with line status | US3-1 |
| 3.3 | Invoice ৳50,000, record ৳30,000 | Balance due ৳20,000 on profile | US3-2 |
| 3.4 | Set a passport expiry to 5 months from today; run `passport_expiry_alerts` | Owner alerted | US3-3 |
| 3.5 | Reply on WhatsApp, log a call and a note | All on one timeline in time order with channel and author | US3-4 |
| 3.6 | Customer with WhatsApp consent and a birthday today; run `send_occasion_greetings` | Template message sent (console provider shows it); without consent → `SKIPPED_NO_CONSENT`; no payment-due or travel-date reminders exist | FR-028, FR-008 |
| 3.7 | As **support** open the profile | Documents tab hidden / document URL 404 unless role has `view_identity_documents` | US3-6 |
| 3.8 | Create a customer with an old due of ৳12,000 (opening balance) and record ৳12,000 against it | First ledger line is the opening balance; then settled | FR-026a |
| 3.9 | Search by passport number | Customer found; passport not shown in results | ajax.md |

### Story 4 — Simple invoices, refunds and reissues

Use demo customer **Rahman Family** and vendor **ABC Consolidator**. Amounts are the spec's worked example (see
[data-model.md](data-model.md#worked-example-spec-us4--us5-used-as-fixed-test-data)).

| # | Steps | Expected | Spec |
|---|---|---|---|
| 4.1 | As **sales.exec1** open the customer → "Create invoice"; add "Air ticket" (vendor ABC, cost ৳72,000, price ৳80,000, PNR/route/date) and "Visa processing fee" (direct, ৳3,000) | Live totals show ৳83,000. exec1 can pick the vendor but sees no cost or profit fields, so the ticket line is saved as "vendor cost missing" for the vendor manager to complete; a user with `view_cost_price` sees and enters the cost and sees profit ৳8,000 + ৳3,000 | US4-1, FR-037 |
| 4.2 | As **sales.manager** repeat 4.1 and click **Save and receive payment**, ৳83,000 cash | One step: invoice confirmed `INV-DHK-2026-…`, status Paid, receipt `RCP-…` issued; ABC ledger +৳72,000; lead (if any) → Won | US4-2, FR-039a |
| 4.3 | Create another invoice and click **Save and send** | Status Unpaid; WhatsApp/email with signed link sent (console provider shows it) | US4-3 |
| 4.4 | On the Unpaid ৳83,000 invoice record ৳20,000 bKash with transaction ID; then the same ID again | Partially Paid, balance ৳63,000, receipt issued; second entry warns "possible duplicate" | US4-4, edge case |
| 4.5 | Set due date to yesterday; run `notify_overdue_invoices` | Overdue badge on list and detail; owner notified; nothing sent to the customer | US4-5 |
| 4.6 | On the Paid invoice from 4.2 click **Reissue** on the ticket: new date, vendor cost ৳5,000, customer charge ৳6,500 | Preview then save: total ৳89,500, balance ৳6,500, status Partially Paid, line status Reissued with old + new details in history; ABC owed ৳77,000 | US4-6, FR-040a |
| 4.7 | New invoice: ticket ৳80,000 (cost ৳72,000) fully paid. **Refund**: vendor returns ৳65,000, refund charge ৳10,000 → submit as exec1; approve as **accounts** | Preview shows customer refund ৳70,000, profit ৳3,000; after approval line Refunded, invoice Refunded, customer credit ৳70,000, ABC shows ৳65,000 pending refund | US4-7, FR-040b |
| 4.8 | exec1 tries to approve own refund | Refused (needs `approve_refund`; requester ≠ approver) | FR-040b |
| 4.9 | Pay out the ৳70,000 by bKash | Refund note `RFN-…` issued and shareable; customer credit ৳0 | FR-040b, FR-042 |
| 4.10 | Alternative to 4.9: keep as credit, then on a new ৳30,000 invoice pay with **customer credit** | New invoice Paid; credit left ৳40,000 | Edge case |
| 4.11 | Refund a line where the customer paid only ৳5,000 and the refund charge is ৳10,000 | Customer refund ৳0; invoice stays open with ৳5,000 due | Edge case |
| 4.12 | Refund a direct visa-fee line | Customer side only; no vendor ledger entry | Edge case |
| 4.13 | Cancel an Unpaid invoice with a vendor line, entering a ৳1,000 vendor cancellation charge | Status Cancelled; vendor cost reversed except ৳1,000 still owed; confirmed invoice cannot be edited or deleted | US5-5, FR-040c |
| 4.14 | VAT on at 15% → confirm a ৳10,000 invoice; reissue it with a ৳2,000 charge; VAT off → confirm another | First: VAT ৳1,500, then reissue adds ৳2,000 + ৳300 VAT; second invoice has no VAT line; first unchanged after toggling | US4-9, FR-038a |
| 4.15 | Print an invoice with a visa line and a ticket line; open its share link | One layout; ticket shows PNR/route, visa shows country/type; no vendor, cost or profit anywhere | US4-10, FR-038 |
| 4.16 | Discount above exec1's role limit | Refused unless approved by a user with `approve_discount` | FR-036 |
| 4.17 | Search for these features: `/quotations/`, `/pos/`, `/inventory/` | 404 — they do not exist | Clarifications 2026-11-24 |
| 4.18 | Confirm an invoice for Rahman Family with an Umrah line whose travel date is in March last year, then open `/customers/repeat/?service=HAJJ_UMRAH&month=<last year>-03` as **sales.manager** | Rahman Family listed with last booking, owner and consent; as **sales.exec1** only own customers appear; a refunded line is not listed | FR-029 |

### Story 5 — Vendor dues

| # | Steps | Expected | Spec |
|---|---|---|---|
| 5.1 | As **vendor.manager** create vendor **XYZ Air** with opening balance ৳100,000 (Musafir owes) | First ledger line = opening balance; balance owed ৳100,000 | US5-3, FR-032a |
| 5.2 | Confirm two ticket invoices with XYZ costs ৳72,000 and ৳40,000 | Ledger lists both, each linked to its invoice line; owed ৳212,000 | US5-1 |
| 5.3 | Record vendor payment ৳150,000 by bank with reference | `VPY-…`; owed ৳62,000 | US5-2, FR-032b |
| 5.4 | Refund the ৳40,000 ticket with vendor refund ৳35,000 | Pending vendor refund ৳35,000; net owed ৳27,000 | US5 independent test |
| 5.5 | Settle the vendor refund as **Adjusted against balance** (and on another refund, as **Received** by bank) | Pending cleared; balance updates; the received refund is recorded against the **City Bank current** money account | US4-8 |
| 5.6 | Confirm a vendor line with no cost | Line and invoice list show "vendor cost missing"; vendor manager adds it later → posted to ledger and audited | Edge case, FR-037 |
| 5.7 | Set a vendor cost due date 2 days ahead; run `alert_vendor_dues` | Vendor manager and accounts alerted; `/vendors/dues/` shows it first | US5-4, FR-033 |
| 5.8 | As exec1 open `/vendors/<uuid>/` | 404/403 — vendor ledger needs `view_cost_price` | FR-003 |
| 5.9 | After 4.x and 5.x add up the rows on XYZ Air's and ABC Consolidator's ledger pages, and on Rahman Family's customer ledger | Each total equals the balance shown at the top of the page (there is no journal or trial balance) | SC-012 |

### Story 6 — Expenses and profit & loss

Start from a fresh demo database (`migrate` + `seed_release1 --demo`, which creates no invoices or expenses)
so the figures below are the only ones in the month. Amounts are the spec's Story 6 independent test (see
[data-model.md](data-model.md#worked-example-spec-us4--us5--us6-used-as-fixed-test-data)).

| # | Steps | Expected | Spec |
|---|---|---|---|
| 6.1 | As **accounts** on a 375 px phone: Accounts → New expense: Office rent ৳6,000, paid from City Bank current, payee "Rahim Properties", attach a receipt photo | Saved as `EXP-DHK-2026-…` in under a minute; in the list and in this month's expense report under Office rent; receipt opens from the expense | US6-1, SC-018 |
| 6.2 | Record Internet & phone ৳1,500 from Cash – Dhaka office; then enter 6.1 again with the same date, amount, category and payee | Second Office rent entry shows "possible duplicate" with a link to the first; cancel it | FR-055 |
| 6.3 | In the same month confirm the Story 4 worked example (ticket ৳80,000, cost ৳72,000; visa fee ৳3,000) and the reissue (vendor ৳5,000, customer ৳6,500); as **owner** open Accounts → Profit & loss for the month | Sales ৳89,500 (Air ticket ৳86,500, Visa ৳3,000); Vendor costs ৳77,000; Gross profit ৳12,500; Expenses ৳7,500 (Office rent ৳6,000, Internet & phone ৳1,500); **Net profit ৳5,000**; previous month column shown; VAT shown only as a note | US6-2, FR-057 |
| 6.4 | Open the month's expense report | Total ৳7,500: Office rent ৳6,000 (80%), Internet & phone ৳1,500 (20%); change vs previous month; 12-month totals; both expenses listed | US6-7, FR-055b |
| 6.5 | In the same month run the US4-7 refund (ticket ৳80,000, cost ৳72,000, vendor returns ৳65,000, charge ৳10,000); reopen the P&L | That ticket adds Sales ৳10,000, Vendor costs ৳7,000, Gross profit ৳3,000 | US6-3 |
| 6.6 | Record a ৳500 courier expense (Booking-related costs) linked to the visa line of the 6.3 invoice; open that invoice as **sales.manager** | Visa line profit ৳2,500 (was ৳3,000); P&L Expenses up by ৳500, Vendor costs unchanged | US6-4, FR-059 |
| 6.7 | Confirm a vendor line without a cost; reopen the P&L | Warning "profit is overstated until 1 vendor cost is entered" with a link to the line | US6-5 |
| 6.8 | Click "Vendor costs – Air ticket" on the P&L | Lines, reissues and refunds listed; their total equals the figure | US6-6, SC-009 |
| 6.9 | Filter the P&L to DHK, then CTG, then all branches | DHK + CTG = all branches for every figure | FR-057, SC-009 |
| 6.10 | Download the P&L and the expense report as CSV; open the print view | CSV opens in Excel with ৳ shown correctly and the filters in the first rows; print view has the company header and no menu | FR-055b, FR-057 |
| 6.11 | Edit the Internet expense to ৳2,000, then delete it, then restore it | Report follows each change at once; audit shows old/new amount, delete and restore | US6-8, FR-005 |
| 6.12 | Pick last month's dates and add a missing vendor cost for a line confirmed last month | Last month's P&L changes; the change is in the audit trail (no period close) | Edge case |
| 6.13 | As **sales.exec1** open `/accounts/profit-loss/` and `/accounts/expenses/` | Not in the menu; 403/404 | US6-9, FR-059a |
| 6.14 | Look for journals, chart of accounts, trial balance, bank reconciliation, balance sheet | None exist (`/accounts/journals/`, `/accounts/chart/` → 404) | Clarifications 2026-11-24 |
| 6.15 | Open the P&L for a month with expenses but no sales (record one ৳1,000 expense dated two months ago, then open that month) | Result shown as **Net loss ৳1,000**; CSV row shows −1000.00 | Edge case, research R23 |
| 6.16 | Open the P&L and the expense report for a custom range of 10–19 of this month | Comparison column covers the 10 days just before (1–9 of this month plus the last day of the previous month) | FR-055b, FR-057 |

### Cross-cutting

| # | Check | Expected |
|---|---|---|
| X.1 | Browse all screens and print an invoice | English only; no language switch; money shown as ৳1,50,000.00 |
| X.2 | Open every Release-1 page at 375 px width | No horizontal scroll; all actions reachable by keyboard |
| X.3 | `python manage.py check --deploy` with production env | No warnings |
| X.4 | Grep logs after the run for demo passport/NID numbers | No matches |
| X.5 | Main screens with demo data (lead list, inbox, conversation, profile, invoice, vendor page, expense list, profit & loss for a year) | Load under 2 s (a one-year P&L under 10 s, SC-007) |
| X.6 | Time a counter sale (4.2) and a reissue (4.6) with a trained user | Under 3 min and under 2 min (SC-005, SC-006) |
| X.10 | Time opening a conversation from the inbox and sending a reply; with the inbox open for 10 min check request logs | Under 30 s of user time (SC-020); polls every 15 s / 5 s, paused while the tab is hidden; each poll under 200 ms |
| X.7 | `curl -I` any page, a share link and a document download; open `/robots.txt` | Every response has `X-Robots-Tag: noindex`; `robots.txt` is `Disallow: /`; no sitemap or `llms.txt` in Release 1 (see `docs/SEO.md`) |
| X.8 | Search `templates/` and `static/` for `style="`, `onclick`, inline `<script>` (other than `json_script` / JSON-LD), `!important`, `#` selectors and hex colours outside `tokens.css` | No matches (Constitution III) |
| X.9 | Turn JavaScript off; create a lead, move its stage, create and confirm an invoice with a payment | Everything works through plain forms (Constitution III) |
