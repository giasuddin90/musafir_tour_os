# Contract: Page Routes (Release 1)

Server-rendered pages. Every route states its access rule (Constitution VI): **Perm** = Django permission
(module → action) checked by `ModulePermissionRequiredMixin`; **Scope** = objects fetched through
`visible_to(user)` (own/team/branch/company per role). An object outside the user's scope returns **404**.
All forms use CSRF; all list pages are paginated (25 per page) and support `?q=` search where noted.

Every route below except `/auth/sign-in/`, `/s/*`, `/webhooks/*` and `/healthz` requires a signed-in user.
There is no second factor and no self-service password reset.

## Auth — `apps/users`

| Method | Path | Purpose | Access |
|---|---|---|---|
| GET/POST | `/auth/sign-in/` | email + password | anonymous; 10 failures / 15 min per email+IP → locked 15 min |
| POST | `/auth/sign-out/` | | signed-in |
| GET/POST | `/me/` | own name, mobile | signed-in |
| GET/POST | `/me/password/` | change own password (current password required) | signed-in |

## Settings — `apps/company`, `apps/users`

| Method | Path | Purpose | Perm |
|---|---|---|---|
| GET/POST | `/settings/company/` | profile, logo, licences | `company.change_companyprofile` |
| GET/POST | `/settings/preferences/` | VAT on/off + rate, SLAs, reminder windows | `company.change_companysettings` |
| GET, GET/POST | `/settings/branches/`, `/settings/branches/new/`, `/settings/branches/<id>/` | branches + working hours | `company.*_branch` |
| GET, GET/POST | `/settings/templates/`, `/settings/templates/<id>/` | English message templates | `company.*_messagetemplate` |
| GET, GET/POST | `/settings/users/`, `/settings/users/new/`, `/settings/users/<id>/` | staff, role, branch, reports-to, deactivate (blocked while owning open work) | `users.*_user` |
| GET/POST | `/settings/users/<id>/reset-password/` | super admin sets a new password; user's other sessions end; audited without the password | `users.reset_password` (super admin only) |
| GET, GET/POST | `/settings/roles/`, `/settings/roles/<id>/` | module actions + data level per module, discount limit | `users.change_role` |
| GET, GET/POST | `/settings/assignment-rules/…` | lead assignment rules | `crm.*_assignmentrule` |
| GET, GET/POST | `/settings/loss-reasons/…` | | `crm.*_lossreason` |
| GET, GET/POST | `/settings/channels/…` | WhatsApp / Messenger accounts (tokens write-only) | `messaging.*_channelaccount` |
| GET | `/settings/audit/` | audit trail, filter by user/object/action/date | `audit.view_auditentry`; company scope |

## CRM — `apps/crm`

| Method | Path | Purpose | Perm / Scope |
|---|---|---|---|
| GET | `/leads/` | list view, filters: stage, score, source, service, owner, branch, overdue; `?q=` | `crm.view_lead` / Scope |
| GET | `/leads/board/` | Kanban by stage (drag uses [ajax.md](ajax.md) `lead-move`) | `crm.view_lead` / Scope |
| GET/POST | `/leads/new/` | quick manual entry (phone, walk-in, other sources) with duplicate check | `crm.add_lead` |
| GET | `/leads/<uuid>/` | lead detail: requirement, timeline, follow-ups, quotations, customer balance | `crm.view_lead` / Scope |
| GET/POST | `/leads/<uuid>/edit/` | requirement details, score | `crm.change_lead` / Scope |
| POST | `/leads/<uuid>/assign/` | manual (re)assign | `crm.assign_lead` / Scope |
| POST | `/leads/<uuid>/lose/` | mark lost with reason | `crm.change_lead` / Scope |
| POST | `/leads/<uuid>/reopen/` | reopen won/lost | `crm.reopen_lead` (Sales Manager+) |
| GET/POST | `/follow-ups/` , `/follow-ups/new/`, `/follow-ups/<id>/done/` | my / team follow-ups, overdue first | `crm.*_followup` / Scope |

## Customers — `apps/customers`

| Method | Path | Purpose | Perm / Scope |
|---|---|---|---|
| GET | `/customers/` | list + search by name/phone/email/passport (hash match) | `customers.view_customer` / Scope |
| GET/POST | `/customers/new/` | create with duplicate check; optional opening balance (FR-026a) | `customers.add_customer` |
| GET | `/customers/<uuid>/` | 360° profile: details, travellers, bookings (invoice lines by service), ledger + balance, documents, timeline, consent | `customers.view_customer` / Scope |
| GET/POST | `/customers/<uuid>/edit/`, `/customers/<uuid>/travellers/…` | | `customers.change_customer` / Scope |
| GET/POST | `/customers/<uuid>/documents/upload/` | upload (PDF/JPEG/PNG, ≤ 10 MB) | `customers.add_customerdocument` / Scope |
| GET | `/customers/<uuid>/documents/<doc-uuid>/` | return the file (private storage; no audit entry) | `customers.view_identity_documents` / Scope |
| POST | `/customers/<uuid>/consent/` | grant / withdraw per channel | `customers.change_customer` / Scope |
| GET | `/customers/<uuid>/ledger/` | full ledger (paginated) | `customers.view_customer` / Scope |
| GET | `/customers/duplicates/`, POST `/customers/duplicates/<id>/merge/` , `/not-duplicate/` | resolve flags | `customers.merge_customer` |

## Messaging — `apps/messaging`

| Method | Path | Purpose | Perm / Scope |
|---|---|---|---|
| POST | `/customers/<uuid>/messages/` | reply on original channel (free-form inside 24 h, template outside) or log call/note | `messaging.add_interaction` / Scope |

## Sales — `apps/sales`, `apps/inventory`, `apps/vendors`

| Method | Path | Purpose | Perm / Scope |
|---|---|---|---|
| GET | `/quotations/` | list | `sales.view_quotation` / Scope |
| GET/POST | `/quotations/new/?lead=<uuid>` | builder: options + lines (per-service line forms) | `sales.add_quotation` |
| GET/POST | `/quotations/<uuid>/` , `/edit/` | detail / edit draft | `sales.*_quotation` / Scope |
| POST | `/quotations/<uuid>/send/` | number + share link via WhatsApp/email; lead → QUOTATION_SENT | `sales.send_quotation` / Scope |
| POST | `/quotations/<uuid>/accept/` | record accepted option | `sales.change_quotation` / Scope |
| POST | `/quotations/<uuid>/convert/` | create draft invoice from accepted option (refused if expired) | `sales.add_invoice` / Scope |
| POST | `/quotations/<uuid>/reissue/` | supersede and copy | `sales.add_quotation` / Scope |
| GET | `/invoices/` | list: status, overdue, service, owner, branch | `sales.view_invoice` / Scope |
| GET/POST | `/invoices/new/`, `/invoices/<uuid>/edit/` | draft only | `sales.add_invoice` / `change_invoice` |
| GET | `/invoices/<uuid>/` | detail: lines, instalments, payments, ledger effect (cost/profit only with `view_cost_price`) | `sales.view_invoice` / Scope |
| POST | `/invoices/<uuid>/issue/` | number, inventory, VAT snapshot, journal | `sales.issue_invoice` / Scope |
| GET | `/invoices/<uuid>/print/` | service-specific print layout | `sales.view_invoice` / Scope |
| POST | `/invoices/<uuid>/share/` | WhatsApp / SMS / email signed link | `sales.view_invoice` / Scope |
| GET/POST | `/invoices/<uuid>/credit-note/` | cancel/adjust (approval) | `sales.approve_creditnote` |
| GET/POST | `/payments/new/?customer=<uuid>` | record manual payment + allocate to invoices/instalments/opening balance | `sales.add_payment` |
| GET | `/payments/`, `/payments/<uuid>/` , `/receipts/<uuid>/print/` | | `sales.view_payment` / Scope |
| GET | `/pos/` | counter screen (uses [ajax.md](ajax.md) `inventory-search`, `customer-search`) | `sales.use_pos` |
| POST | `/pos/checkout/` | create + issue invoice + record payment in one transaction | `sales.use_pos` |
| GET | `/inventory/` | available items (cost hidden without `view_cost_price`) | `inventory.view_inventoryitem` / Scope |
| GET/POST | `/vendors/`, `/vendors/new/`, `/vendors/<id>/` | minimal directory | `vendors.*_vendor` |
| GET/POST | `/vendors/purchases/new/` | purchase → inventory + journal | `vendors.add_vendorpurchase` |

## Public signed links — `apps/sales`

| Method | Path | Purpose | Access |
|---|---|---|---|
| GET | `/s/q/<signed-token>/`, `/s/i/<signed-token>/`, `/s/r/<signed-token>/` | read-only quotation / invoice / receipt for the customer | valid `TimestampSigner` token (30 days); no cost, owner or internal notes; `noindex`; `Cache-Control: private, no-store` |

## Webhooks and health

See [webhooks.md](webhooks.md). `GET /healthz` → `200 {"db": "ok", "redis": "ok"}` (no auth, no data).
