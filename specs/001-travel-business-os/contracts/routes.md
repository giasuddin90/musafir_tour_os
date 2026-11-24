# Contract: Page Routes (Release 1)

Server-rendered pages. Every route states its access rule (Constitution VI): **Perm** = Django permission
(module → action) checked by `ModulePermissionRequiredMixin`; **Scope** = objects fetched through
`visible_to(user)` (own/team/branch/company per role). An object outside the user's scope returns **404**.
All forms use CSRF; all list pages are paginated (25 per page) and support `?q=` search where noted.

Every route below except `/auth/sign-in/`, `/s/*`, `/webhooks/*`, `/healthz` and `/robots.txt` requires a signed-in user.
There is no second factor and no self-service password reset.

## Auth — `users`

| Method | Path | Purpose | Access |
|---|---|---|---|
| GET/POST | `/auth/sign-in/` | email + password | anonymous; 10 failures / 15 min per email+IP → locked 15 min |
| POST | `/auth/sign-out/` | | signed-in |
| GET/POST | `/me/` | own name, mobile | signed-in |
| GET/POST | `/me/password/` | change own password (current password required) | signed-in |

## Settings — `company`, `users`

| Method | Path | Purpose | Perm |
|---|---|---|---|
| GET/POST | `/settings/company/` | profile, logo, licences | `company.change_companyprofile` |
| GET/POST | `/settings/preferences/` | VAT on/off + rate, SLAs, alert windows | `company.change_companysettings` |
| GET, GET/POST | `/settings/branches/`, `/settings/branches/new/`, `/settings/branches/<id>/` | branches + working hours | `company.*_branch` |
| GET, GET/POST | `/settings/templates/`, `/settings/templates/<id>/` | English message templates | `company.*_messagetemplate` |
| GET, GET/POST | `/settings/users/`, `/settings/users/new/`, `/settings/users/<id>/` | staff, role, branch, reports-to, deactivate (blocked while owning open work) | `users.*_user` |
| GET/POST | `/settings/users/<id>/reset-password/` | super admin sets a new password; user's other sessions end; audited without the password | `users.reset_password` (super admin only) |
| GET, GET/POST | `/settings/roles/`, `/settings/roles/<id>/` | module actions + data level per module, discount limit | `users.change_role` |
| GET, GET/POST | `/settings/assignment-rules/…` | lead assignment rules | `crm.*_assignmentrule` |
| GET, GET/POST | `/settings/loss-reasons/…` | | `crm.*_lossreason` |
| GET, GET/POST | `/settings/channels/…` | WhatsApp / Messenger accounts (secrets stay in env; page shows only the env prefix) | `messaging.*_channelaccount` |
| GET | `/settings/audit/` | audit trail, filter by user/object/action/date | `audit.view_auditentry`; company scope |

## CRM — `crm`

| Method | Path | Purpose | Perm / Scope |
|---|---|---|---|
| GET | `/leads/` | list view, filters: stage, score, source, service, owner, branch, overdue; `?q=` | `crm.view_lead` / Scope |
| GET | `/leads/board/` | Kanban by stage (drag uses [ajax.md](ajax.md) `lead-move`) | `crm.view_lead` / Scope |
| GET/POST | `/leads/new/` | quick manual entry (phone, walk-in, other sources) with duplicate check | `crm.add_lead` |
| GET | `/leads/<uuid>/` | lead detail: requirement, timeline, follow-ups, invoices, customer balance; "Create invoice" button | `crm.view_lead` / Scope |
| GET/POST | `/leads/<uuid>/edit/` | requirement details, score | `crm.change_lead` / Scope |
| POST | `/leads/<uuid>/assign/` | manual (re)assign | `crm.assign_lead` / Scope |
| POST | `/leads/<uuid>/lose/` | mark lost with reason | `crm.change_lead` / Scope |
| POST | `/leads/<uuid>/reopen/` | reopen won/lost | `crm.reopen_lead` (Sales Manager+) |
| GET/POST | `/follow-ups/` , `/follow-ups/new/`, `/follow-ups/<id>/done/` | my / team follow-ups, overdue first | `crm.*_followup` / Scope |

## Customers — `customers`

| Method | Path | Purpose | Perm / Scope |
|---|---|---|---|
| GET | `/customers/` | list + search by name/phone/email/passport (exact match) | `customers.view_customer` / Scope |
| GET/POST | `/customers/new/` | create with duplicate check; optional opening balance (FR-026a) | `customers.add_customer` |
| GET | `/customers/<uuid>/` | 360° profile: details, travellers, bookings (invoice lines by service with line status), ledger + balance, customer credit, documents, timeline, consent; "Create invoice" button | `customers.view_customer` / Scope |
| GET/POST | `/customers/<uuid>/edit/`, `/customers/<uuid>/travellers/…` | | `customers.change_customer` / Scope |
| GET/POST | `/customers/<uuid>/documents/upload/` | upload (PDF/JPEG/PNG, ≤ 10 MB) | `customers.add_customerdocument` / Scope |
| GET | `/customers/<uuid>/documents/<doc-uuid>/` | return the file (private storage; no audit entry) | `customers.view_identity_documents` / Scope |
| POST | `/customers/<uuid>/consent/` | grant / withdraw per channel | `customers.change_customer` / Scope |
| GET | `/customers/<uuid>/ledger/` | full ledger (paginated, running balance; rows from research R18) | `customers.view_customer` / Scope |
| GET | `/customers/repeat/?service=HAJJ_UMRAH&month=2025-03` | customers due for a repeat service (FR-029): travelled with that service in that month; defaults to the same month last year; "Add follow-up" per row | `customers.view_customer` / Scope |
| GET | `/customers/duplicates/`, POST `/customers/duplicates/<id>/merge/` , `/not-duplicate/` | resolve flags | `customers.merge_customer` |

## Messaging — `messaging`

| Method | Path | Purpose | Perm / Scope |
|---|---|---|---|
| POST | `/customers/<uuid>/messages/` | reply on original channel (free-form inside 24 h, template outside) or log call/note; replies go through the same `reply_in_conversation()` as the inbox | `messaging.add_interaction` / Scope |
| GET | `/inbox/` | Conversations inbox (FR-019b): list with contact, channel, last message, time, unread count, owner, lead stage; newest activity first; filters `channel`, `unread`, `mine`, `unassigned`, `stage`; `?q=` name/phone/message text; live updates via [ajax.md](ajax.md) `inbox-poll` | `messaging.view_conversation` / Scope (+ unassigned with `messaging.view_unassigned_conversation`) |
| GET | `/inbox/<uuid>/` | one conversation (FR-019c): full history (oldest at top, "Load earlier" pages of 50), lead and customer summary (stage, score, owner, balance; cost never shown), reply box with window countdown, templates when closed, internal notes, attachments; opening it marks it read | `messaging.view_conversation` / Scope |
| POST | `/inbox/<uuid>/reply/` | send text, file (multipart) or template (`template_key` + params) — works without JS; JS uses `conversation-reply` | `messaging.add_interaction` / Scope |
| POST | `/inbox/<uuid>/note/` | add an internal note (never sent) | `messaging.add_interaction` / Scope |
| POST | `/inbox/<uuid>/take/` | take an unassigned conversation (assigns its lead and customer to me) | `messaging.view_unassigned_conversation` |
| POST | `/inbox/<uuid>/assign/` | assign the conversation's lead to a user (manager) | `crm.assign_lead` / Scope |
| POST | `/inbox/<uuid>/messages/<id>/retry/` | retry a FAILED reply | `messaging.add_interaction` / Scope |
| GET | `/inbox/<uuid>/attachments/<id>/` | return a chat file (private storage; `Content-Disposition` by type) | `messaging.view_conversation` / Scope |
| POST | `/inbox/<uuid>/attachments/<id>/save/` | "Save to documents": choose document type and traveller → vault document | `customers.add_customerdocument` / Scope |

There is no route to edit or delete a WhatsApp/Messenger message (FR-019h). The sidebar shows "Inbox" with the
user's unread total (from `inbox-poll`).

## Sales — `sales`

There are no quotation, POS or inventory routes.

| Method | Path | Purpose | Perm / Scope |
|---|---|---|---|
| GET, GET/POST | `/settings/services/`, `/settings/services/new/`, `/settings/services/<id>/` | service list (type, default price, default vendor) | `sales.*_serviceitem` |
| GET | `/invoices/` | list; filters: status, overdue, service type, owner, branch, date, "vendor cost missing"; `?q=` (number, customer, PNR, ticket no.) | `sales.view_invoice` / Scope |
| GET/POST | `/invoices/new/?customer=<uuid>` or `?lead=<uuid>` | the single invoice screen (research R19); POST `action` = `draft` \| `send` \| `pay` | `sales.add_invoice` |
| GET/POST | `/invoices/<uuid>/edit/` | edit a **draft** only (confirmed → 404) | `sales.change_invoice` / Scope |
| POST | `/invoices/<uuid>/delete/` | delete a **draft** only (soft delete) | `sales.delete_invoice` / Scope |
| POST | `/invoices/<uuid>/confirm/` | confirm a draft (`action` = `send` \| `pay` \| none) | `sales.add_invoice` / Scope |
| GET | `/invoices/<uuid>/` | detail: status badge, balance, payments, each line as a card with service status, history and actions; cost/profit only with `sales.view_cost_price` | `sales.view_invoice` / Scope |
| GET | `/invoices/<uuid>/print/` | one print layout; no vendor/cost/profit | `sales.view_invoice` / Scope |
| POST | `/invoices/<uuid>/share/` | WhatsApp / SMS / email signed link | `sales.view_invoice` / Scope |
| POST | `/invoices/<uuid>/cancel/` | cancel (no money settled) with reason and optional vendor cancellation charges per line | `sales.cancel_invoice` / Scope |
| GET/POST | `/invoices/<uuid>/lines/<line-id>/vendor-cost/` | fill in or correct vendor, cost, reference, due date | `sales.view_cost_price` + (`sales.change_invoiceline` or `vendors.change_vendor`) / Scope |
| GET/POST | `/invoices/<uuid>/lines/<line-id>/reissue/` | reissue form (modal): new details, vendor cost, customer charge, reason | `sales.reissue_invoiceline` / Scope |
| GET/POST | `/invoices/<uuid>/lines/<line-id>/refund/` | request refund (modal): reason, vendor refund amount, refund charge, live preview | `sales.request_refund` / Scope |
| GET/POST | `/invoices/<uuid>/refund/` | request refund for all lines at once | `sales.request_refund` / Scope |
| GET | `/refunds/?status=REQUESTED` | refunds waiting for approval; vendor refunds pending | `sales.view_linerefund` / Scope |
| POST | `/refunds/<uuid>/approve/`, `/refunds/<uuid>/reject/` | approve (snapshots the refund amounts; customer refund becomes credit) / reject with reason | `sales.approve_refund` |
| GET/POST | `/refunds/<uuid>/pay-out/` | pay customer refund (method, account, reference) → refund note | `sales.add_customerrefundpayout` / Scope |
| GET/POST | `/payments/new/?customer=<uuid>&invoice=<uuid>` | record payment; allocate to invoices / opening balance; use customer credit | `sales.add_payment` |
| GET | `/payments/`, `/payments/<uuid>/`, `/receipts/<uuid>/print/`, `/refund-notes/<uuid>/print/` | | `sales.view_payment` / Scope |
| GET/POST | `/customers/<uuid>/credit/pay-out/` | pay out general customer credit | `sales.add_customerrefundpayout` / Scope |

## Vendors — `vendors`

| Method | Path | Purpose | Perm / Scope |
|---|---|---|---|
| GET | `/vendors/` | directory with balance owed and pending refunds per vendor; `?q=`, type filter | `vendors.view_vendor` |
| GET/POST | `/vendors/new/`, `/vendors/<uuid>/edit/` | create/edit; optional opening balance on create (FR-032a) | `vendors.add_vendor` / `change_vendor` |
| GET | `/vendors/<uuid>/` | vendor page: balance owed, dues list, pending vendor refunds, ledger (paginated, running balance, each entry linked to its invoice line or payment) | `vendors.view_vendor` + `sales.view_cost_price` |
| GET/POST | `/vendors/<uuid>/payments/new/` | record vendor payment; optional allocation to lines | `vendors.add_vendorpayment` |
| GET/POST | `/vendors/refunds/<refund-uuid>/settle/` | mark vendor refund RECEIVED (method, account, reference) or ADJUSTED | `vendors.settle_vendor_refund` |
| GET | `/vendors/dues/` | all vendors: unpaid costs oldest due first + pending vendor refunds | `vendors.view_vendor` + `sales.view_cost_price` |

## Accounts — `finance`

Simple accounting only: no chart of accounts, journals, reconciliation, balance sheet or period close.

| Method | Path | Purpose | Perm / Scope |
|---|---|---|---|
| GET, GET/POST | `/settings/money-accounts/`, `/settings/money-accounts/new/`, `/settings/money-accounts/<id>/` | cash / bank / bKash / Nagad / card accounts (name, kind, branch, active) | `finance.*_moneyaccount` |
| GET, GET/POST | `/settings/expense-categories/`, `/settings/expense-categories/new/`, `/settings/expense-categories/<id>/` | categories (deactivate only once used) | `finance.*_expensecategory` |
| GET | `/accounts/expenses/` | list; filters: date range, branch, category, money account, recorded by, deleted; `?q=` (number, payee, note); total of the filtered rows | `finance.view_expense` / Scope |
| GET/POST | `/accounts/expenses/new/` | one short mobile-first form; possible-duplicate warning; "Save and add another" | `finance.add_expense` |
| GET | `/accounts/expenses/<uuid>/` | detail with receipt preview, linked invoice line, history | `finance.view_expense` / Scope |
| GET/POST | `/accounts/expenses/<uuid>/edit/` | edit (audited) | `finance.change_expense` / Scope |
| POST | `/accounts/expenses/<uuid>/delete/`, `/accounts/expenses/<uuid>/restore/` | soft delete / restore (audited) | `finance.delete_expense` / Scope |
| GET | `/accounts/expenses/<uuid>/receipt/` | return the receipt file (private storage, `Cache-Control: no-store`) | `finance.view_expense` / Scope |
| GET | `/accounts/expense-report/?start=&end=&branch=&category=&account=&owner=` | expense report (FR-055b); `&format=csv` downloads CSV; `/accounts/expense-report/print/` print layout | `finance.view_expense` / Scope |
| GET | `/accounts/profit-loss/?start=&end=&branch=` | profit & loss with previous period, VAT note and vendor-cost-missing warning (FR-057); `&format=csv`; `/accounts/profit-loss/print/` | `finance.view_profit_loss` |
| GET | `/accounts/profit-loss/rows/?figure=&key=&start=&end=&branch=` | records behind one figure (drill-down), paginated, with their total | `finance.view_profit_loss` |

## Public signed links — `sales`

| Method | Path | Purpose | Access |
|---|---|---|---|
| GET | `/s/i/<signed-token>/`, `/s/r/<signed-token>/`, `/s/n/<signed-token>/` | read-only invoice / receipt / refund note for the customer | valid `TimestampSigner` token (30 days); no vendor, cost, owner or internal notes; `noindex`; `Cache-Control: private, no-store` |

## Webhooks and health

See [webhooks.md](webhooks.md). `GET /healthz` → `200 {"db": "ok", "redis": "ok"}` (no auth, no data).

## Search engines (Constitution IX)

Release 1 has no public marketing pages. `GET /robots.txt` (`core/views.py`, no auth) returns `Disallow: /`;
every response (pages, share links, document downloads) carries `X-Robots-Tag: noindex` from core middleware
and `base.html` renders `<meta name="robots" content="noindex">`. No `sitemap.xml` or `llms.txt` until the
first public page; `docs/SEO.md` records this.
