# Contract: JSON Endpoints for Vanilla JS (Release 1)

Plain Django views returning `JsonResponse` (no DRF — Constitution III/VII). All require a signed-in session, the listed permission, and send/accept the CSRF token (`X-CSRFToken` header)
for non-GET requests. Objects are fetched through `visible_to(user)`.

Common error shape (HTTP 400/403/404/409):

```json
{ "ok": false, "error": { "code": "LOSS_REASON_REQUIRED", "message": "Select a loss reason." } }
```

`message` is plain English. JS modules must show loading, empty and error states.

---

## `lead-move` — POST `/leads/<uuid>/move/`

Perm `crm.change_lead`. Used by the Kanban drag and the keyboard "Move to stage" menu.

Request: `{ "to_stage": "LOST", "loss_reason_id": 3, "loss_note": "Too expensive" }`
(`loss_reason_id` required only for `LOST`; `WON`/`LOST` → reopen requires `crm.reopen_lead`).

200: `{ "ok": true, "lead": { "id": "<uuid>", "stage": "LOST", "stage_label": "Lost", "closed_at": "…" } }`

Errors: `LOSS_REASON_REQUIRED` (400), `INVALID_TRANSITION` (409), `REOPEN_NOT_ALLOWED` (403).

## `lead-score` — POST `/leads/<uuid>/score/`

Perm `crm.change_lead`. Request `{ "score": "HOT" | "WARM" | "COLD" | null }` → 200 `{ "ok": true, "score": "HOT" }`.

## `customer-search` — GET `/api/customers/search/?q=<text>`

Perm `customers.view_customer`. `q` ≥ 2 chars; matches name (contains), phone (normalised), email, passport
number (exact, via keyed hash). Max 10 results.

200: `{ "ok": true, "results": [ { "id": "<uuid>", "name": "…", "phone": "+8801…", "type": "FAMILY", "balance_due": "20000.00", "url": "/customers/<uuid>/" } ] }`

Passport numbers are never returned.

## `duplicate-check` — GET `/api/customers/duplicate-check/?phone=&email=&passport=`

Perm `customers.add_customer` or `crm.add_lead`. 200:
`{ "ok": true, "matches": [ { "id": "<uuid>", "name": "…", "matched_on": ["PHONE"] } ], "conflict": false }`

## `inventory-search` — GET `/api/inventory/search/?service=AIR_TICKET&q=JED`

Perm `inventory.view_inventoryitem`. Only items with `quantity_available > 0` and not expired.

200: `{ "ok": true, "results": [ { "id": 12, "title": "DAC–JED 12 Mar SV805", "available": 8, "suggested_price": "85000.00", "unit_cost": "72000.00" } ] }`

`unit_cost` is omitted unless the user has `view_cost_price`.

## `pos-quote` — POST `/api/pos/quote/`

Perm `sales.use_pos`. Prices a cart without saving (applies discount limit and VAT setting).

Request: `{ "customer_id": "<uuid>", "lines": [ { "inventory_item_id": 12, "quantity": 2, "unit_price": "85000.00", "discount": "0.00" } ] }`

200: `{ "ok": true, "subtotal": "170000.00", "discount": "0.00", "vat_rate": "15.00", "vat_amount": "25500.00", "total": "195500.00", "warnings": [] }`

Errors: `DISCOUNT_OVER_LIMIT` (403), `INSUFFICIENT_INVENTORY` (409, includes `available`).

Final sale is the form POST `/pos/checkout/` (see [routes.md](routes.md)); `INSUFFICIENT_INVENTORY` is
re-checked under row lock there.

## `payment-duplicate-check` — GET `/api/payments/duplicate-check/?method=BKASH&reference=8N7…`

Perm `sales.add_payment`. 200 `{ "ok": true, "duplicate": true, "payment": { "number": "PAY-DHK-2026-00031", "amount": "20000.00", "received_on": "2026-11-20" } }`.

## `notifications` — GET `/api/notifications/?unread=1`

Perm: signed-in. Overdue follow-ups, reassigned leads, passport-expiry alerts for the user.
`{ "ok": true, "count": 3, "items": [ { "kind": "FOLLOW_UP_OVERDUE", "text": "…", "url": "…", "at": "…" } ] }`;
POST `/api/notifications/<id>/read/`.
