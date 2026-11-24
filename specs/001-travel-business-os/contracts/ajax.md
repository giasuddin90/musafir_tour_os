# Contract: JSON Endpoints for Vanilla JS (Release 1)

Plain Django views returning `JsonResponse` (no DRF — Constitution III/VII). All require a signed-in session,
the listed permission, and send/accept the CSRF token (`X-CSRFToken` header) for non-GET requests. Objects are
fetched through `visible_to(user)`. Every page also works without JS (full form POST); these endpoints only make
it faster.

Common error shape (HTTP 400/403/404/409):

```json
{ "ok": false, "error": { "code": "LOSS_REASON_REQUIRED", "message": "Select a loss reason." } }
```

`message` is plain English. JS modules must show loading, empty and error states. Money is sent and returned as
decimal strings (`"80000.00"`). Fields marked † are omitted unless the user has `sales.view_cost_price`.

---

## CRM

### `lead-move` — POST `/leads/<uuid>/move/`
Perm `crm.change_lead`. Kanban drag and keyboard "Move to stage" menu.
Request `{ "to_stage": "LOST", "loss_reason_id": 3, "loss_note": "Too expensive" }` (`loss_reason_id` only for
LOST; reopening WON/LOST needs `crm.reopen_lead`).
200 `{ "ok": true, "lead": { "id": "<uuid>", "stage": "LOST", "stage_label": "Lost", "closed_at": "…" } }`.
Errors: `LOSS_REASON_REQUIRED` (400), `INVALID_TRANSITION` (409), `REOPEN_NOT_ALLOWED` (403).

### `lead-score` — POST `/leads/<uuid>/score/`
Perm `crm.change_lead`. `{ "score": "HOT" | "WARM" | "COLD" | null }` → `{ "ok": true, "score": "HOT" }`.

## Customers

### `customer-search` — GET `/api/customers/search/?q=<text>`
Perm `customers.view_customer`. `q` ≥ 2 chars; matches name, phone (normalised), email, passport (exact).
Max 10. `{ "ok": true, "results": [ { "id": "<uuid>", "name": "…", "phone": "+8801…", "type": "FAMILY",
"balance_due": "20000.00", "credit": "0.00", "url": "/customers/<uuid>/" } ] }`. Passport numbers never returned.

### `duplicate-check` — GET `/api/customers/duplicate-check/?phone=&email=&passport=`
Perm `customers.add_customer` or `crm.add_lead`.
`{ "ok": true, "matches": [ { "id": "<uuid>", "name": "…", "matched_on": ["PHONE"] } ], "conflict": false }`.

### `customer-travellers` — GET `/api/customers/<uuid>/travellers/`
Perm `sales.add_invoice`. `{ "ok": true, "results": [ { "id": 41, "name": "…", "passport_expiry": "2027-05-01",
"passport_warning": false } ] }` — used by the invoice line traveller picker.

## Invoice screen (`static/js/modules/invoice.js`)

### `service-search` — GET `/api/services/search/?q=umrah`
Perm `sales.add_invoice`. Active service-list items, max 10:
`{ "ok": true, "results": [ { "id": 7, "name": "Umrah package", "service_type": "HAJJ_UMRAH",
"default_price": "185000.00", "default_vendor": { "id": "<uuid>", "name": "Al-Safa Travels" } † } ] }`.

### `vendor-search` — GET `/api/vendors/search/?q=abc&type=CONSOLIDATOR`
Perm `sales.view_cost_price`. Active vendors, max 10: `{ "ok": true, "results": [ { "id": "<uuid>", "name": "ABC
Consolidator", "type": "CONSOLIDATOR" } ] }`.

### `invoice-price` — POST `/api/invoices/price/`
Perm `sales.add_invoice`. Prices an unsaved invoice (no writes). Applies discount limit and the current VAT
setting.

Request:
```json
{ "customer_id": "<uuid>",
  "lines": [
    { "service_type": "AIR_TICKET", "quantity": 1, "unit_price": "80000.00", "discount": "0.00",
      "vendor_id": "<uuid>", "vendor_cost": "72000.00" },
    { "service_type": "VISA", "quantity": 1, "unit_price": "3000.00", "discount": "0.00" } ] }
```
200:
```json
{ "ok": true, "subtotal": "83000.00", "discount_total": "0.00", "vat_applies": false, "vat_rate": null,
  "vat_amount": "0.00", "total": "83000.00", "customer_credit_available": "0.00",
  "lines": [ { "line_total": "80000.00", "profit": "8000.00" † }, { "line_total": "3000.00", "profit": "3000.00" † } ],
  "warnings": [ { "line": 0, "code": "PASSPORT_EXPIRES_SOON" } ] }
```
Errors: `DISCOUNT_OVER_LIMIT` (403, needs `sales.approve_discount`), `VALIDATION_ERROR` (400 with per-field list).

### `reissue-preview` — POST `/api/invoices/<uuid>/lines/<line-id>/reissue-preview/`
Perm `sales.reissue_invoiceline`. `{ "vendor_cost": "5000.00", "customer_charge": "6500.00" }` →
`{ "ok": true, "invoice_total_after": "89500.00", "balance_due_after": "6500.00", "status_after":
"PARTIALLY_PAID", "line_profit_after": "9500.00" †, "vendor_balance_after": "77000.00" † }`.

### `refund-preview` — POST `/api/invoices/<uuid>/lines/<line-id>/refund-preview/`
Perm `sales.request_refund`. `{ "vendor_refund_amount": "65000.00", "refund_charge": "10000.00" }` →
`{ "ok": true, "line_current_total": "80000.00", "paid_for_line": "80000.00", "revenue_reversed": "70000.00",
"customer_refund": "70000.00", "customer_still_owes": "0.00", "vendor_penalty": "7000.00" †,
"line_profit_after": "3000.00" †, "status_after": "REFUNDED" }`.
Errors: `REFUND_CHARGE_TOO_HIGH` (400), `VENDOR_REFUND_TOO_HIGH` (400), `REFUND_ALREADY_OPEN` (409).

## Payments

### `payment-duplicate-check` — GET `/api/payments/duplicate-check/?method=BKASH&reference=8N7…`
Perm `sales.add_payment` or `vendors.add_vendorpayment`. `{ "ok": true, "duplicate": true, "payment": {
"number": "RCP-DHK-2026-00031", "amount": "20000.00", "date": "2026-11-20" } }` — checks customer and vendor
payments.

## Accounts (`static/js/modules/expense.js`)

### `expense-duplicate-check` — GET `/api/expenses/duplicate-check/?spent_on=2026-11-05&amount=6000.00&category=1&payee=Rahim%20Properties`
Perm `finance.add_expense`. `{ "ok": true, "duplicate": true, "expense": { "number": "EXP-DHK-2026-00012",
"amount": "6000.00", "date": "2026-11-05", "url": "/accounts/expenses/<uuid>/" } }` — a warning only; the form can
still be saved.

### `invoice-line-search` — GET `/api/invoice-lines/search/?q=INV-DHK-2026-00031`
Perm `finance.add_expense`. Lines on CONFIRMED invoices in the user's scope, matched by invoice number, customer
name, PNR or ticket number, max 10: `{ "ok": true, "results": [ { "id": 812, "label": "INV-DHK-2026-00031 ·
Visa processing fee · Rahman Family", "invoice_url": "/invoices/<uuid>/" } ] }` — used to link a booking-related
expense to its line.

## Conversations inbox (`static/js/modules/inbox.js`, research R25)

Polling only (no WebSockets). The module polls `inbox-poll` every 15 s on every page (sidebar badge) and on
`/inbox/` (list), and `conversation-poll` every 5 s while a conversation is open; it pauses while the tab is
hidden and backs off to 60 s after an error. Out-of-scope conversation ids return 404.

### `inbox-poll` — GET `/api/inbox/?since=<iso-datetime>&channel=&unread=&mine=&unassigned=&stage=&q=`
Perm `messaging.view_conversation`. Conversations whose last activity is after `since` (all of page 1 when
omitted), max 25, newest first, plus the user's unread total:
`{ "ok": true, "now": "2026-11-24T15:04:05+06:00", "unread_total": 7, "conversations": [ { "id": "<uuid>",
"channel": "WHATSAPP", "contact_name": "Rahim Uddin", "contact_phone": "+8801711000001", "last_message":
"Umrah package for 2 in March", "last_message_at": "…", "unread": 3, "owner": { "id": 12, "name": "…" } | null,
"lead_stage": "NEW", "window_open": true, "url": "/inbox/<uuid>/" } ] }`. Passport/NID never returned.

### `conversation-poll` — GET `/api/inbox/<uuid>/messages/?after=<interaction-id>&status_since=<iso>`
Perm `messaging.view_conversation` / Scope. New messages after `after` (oldest first, max 50), status changes
of outbound messages since `status_since`, the reply window, and who else is here; marks returned inbound
messages read for this user:
`{ "ok": true, "now": "…", "messages": [ { "id": 9012, "direction": "INBOUND" | "OUTBOUND" | "INTERNAL",
"type": "TEXT", "body": "…", "author": "Customer" | "<staff name>" | "Sent outside the system", "at": "…",
"status": "READ" | null, "error": null, "edited": false, "deleted_by_customer": false, "attachments": [ {
"id": 77, "kind": "IMAGE", "name": "passport.jpg", "url": "/inbox/<uuid>/attachments/77/", "saved": false } ]
} ], "statuses": [ { "id": 9008, "status": "DELIVERED", "error": null } ], "window": { "open": true,
"ends_at": "…" }, "presence": [ { "name": "…", "typing": false } ] }`.

### `conversation-reply` — POST `/api/inbox/<uuid>/reply/` (JSON or multipart)
Perm `messaging.add_interaction` / Scope. `{ "text": "…" }` or multipart `file` (+ optional `text` as caption)
or `{ "template_key": "DOCUMENT_READY", "params": ["…"] }`.
201 `{ "ok": true, "message": { …same shape as above, "status": "QUEUED" } }`.
Errors: `EMPTY_REPLY` (400), `FILE_INVALID` (400), `REPLY_WINDOW_CLOSED` (409), `TEMPLATE_UNSUPPORTED` (409),
`CONSENT_WITHDRAWN` (409).

### `conversation-retry` — POST `/api/inbox/<uuid>/messages/<id>/retry/`
Perm `messaging.add_interaction` / Scope. 200 `{ "ok": true, "message": { …, "status": "QUEUED" } }`; errors
`NOT_FAILED` (409), `REPLY_WINDOW_CLOSED` (409).

### `conversation-presence` — POST `/api/inbox/<uuid>/presence/`
Perm `messaging.view_conversation` / Scope. `{ "typing": true }` → `{ "ok": true }`; sent every 10 s while the
conversation is open and on typing start/stop; stored for 30 s in the cache only.

### `conversation-take` — POST `/api/inbox/<uuid>/take/`
Perm `messaging.view_unassigned_conversation`. 200 `{ "ok": true, "owner": { "id": 12, "name": "…" } }`; error
`ALREADY_ASSIGNED` (409) with the current owner's name.

## Notifications

### `notifications` — GET `/api/notifications/?unread=1`
Perm: signed-in. New conversation messages (one per unread conversation), failed replies, overdue follow-ups, reassigned leads, passport-expiry alerts, refunds waiting for approval,
vendor dues in 3 days, vendor cost missing on own invoices.
`{ "ok": true, "count": 3, "items": [ { "kind": "REFUND_AWAITING_APPROVAL", "text": "…", "url": "…", "at": "…" } ] }`;
POST `/api/notifications/<id>/read/`.
