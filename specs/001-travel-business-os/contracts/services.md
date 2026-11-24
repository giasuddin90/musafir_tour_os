# Contract: Cross-App Service Functions (Release 1)

Constitution I: an app may use another app **only** through that app's `services.py`. Views never import
another app's models. Signatures are typed; all money is `Decimal`; every money function runs in one
`transaction.atomic()` block, locks the rows it changes (`select_for_update()`), posts exactly one balanced
journal entry (or none), and writes an audit entry. Invoice and line totals and statuses are derived
([data-model.md](../data-model.md)), so no service recalculates or stores them. Errors are subclasses of
`core.exceptions.DomainError` with a stable `code` (used by [ajax.md](ajax.md)).

## core.services
- `next_document_number(doc_type: str, branch: Branch, on: date) -> str` — gapless, row-locked.

## users.services
- `visible_scope(user, module) -> DataScope` · `team_user_ids(user) -> set[int]` (cached per request).
- `reset_password(target, new_password, by_user) -> None` — super admin only; ends target's sessions; audits
  `PASSWORD_RESET` without the password.
- `register_failed_sign_in(email, ip) -> bool` / `is_sign_in_locked(email, ip) -> bool`.
- `can_deactivate(user) -> list[str]` — blocking reasons (open leads, follow-ups, draft invoices, refunds
  awaiting their approval).

## company.services
- `get_settings() -> CompanySettings` (cached) · `get_profile() -> CompanyProfile`.
- `render_template(key, channel, context: dict) -> RenderedMessage`.

## audit.services
- `record(actor, action, target, changes: dict | None = None, request=None) -> None`.

## customers.services
- `find_matches(phone=None, email=None, passport=None, nid=None, whatsapp_id=None, psid=None) -> MatchResult`.
- `get_or_create_from_contact(contact, owner, branch) -> tuple[Customer, bool]` — flags conflicts.
- `merge_customers(survivor, duplicate, by_user) -> Customer`.
- `has_consent(customer, channel) -> bool` · `record_consent(customer, channel, status, source, by_user=None)`.
- `customers_with_passport_expiring(within_months) -> QuerySet`.
- `create_opening_balance(customer, direction, amount, as_of, note, by_user) -> CustomerOpeningBalance`.
- `service_history(customer) -> list[ServiceHistoryRow]` — calls `sales.services.lines_for_customer`.

## crm.services
- `ingest_inbound_message(msg) -> Lead | None` · `create_manual_lead(data, by_user) -> Lead`.
- `assign_lead(lead, by_user=None, user=None) -> Lead` · `reassign_unanswered_leads(now) -> int`.
- `move_stage(lead, to_stage, by_user, loss_reason=None, note="") -> Lead`.
- `on_invoice_confirmed(lead_id) -> None` — moves the lead to WON.
- `send_follow_up_reminders(now) -> int` · `notify_overdue_follow_ups(now) -> int` (notifies only; overdue is derived).

## messaging.services
- `send_to_customer(customer, template_key, context, context_object=None, *, purpose) -> OutboundMessage`.
- `share_document(customer, document, channels, by_user) -> list[OutboundMessage]` — invoice / receipt /
  refund note signed link.
- `reply(customer, channel, text, by_user) -> Interaction` · `log_interaction(...)` · `timeline(customer, page)`.

## vendors.services
- `create_vendor(data, opening_balance=None, by_user) -> Vendor` — posts the opening balance.
- `record_vendor_payment(vendor, data, allocations, by_user) -> VendorPayment`.
- `settle_vendor_refund(refund, mode: "RECEIVED" | "ADJUSTED", data, by_user) -> LineRefund`.
- `vendor_balance(vendor) -> VendorBalance` (owed, pending refunds, net).
- `vendor_ledger(vendor, page) -> Page[LedgerRow]` · `dues(vendor=None, within_days=None) -> list[DueRow]`.
- `alert_vendor_dues(today) -> int`.

## sales.services
- `price_invoice(customer, lines, by_user) -> PricedInvoice` — no writes; discount limit; VAT setting.
- `save_draft(data, by_user, invoice=None) -> Invoice`.
- `confirm_invoice(invoice, by_user, *, send_via=None, payment=None) -> tuple[Invoice, Payment | None]` —
  number, VAT snapshot, revenue entry, vendor-cost entries for lines with cost, lead → WON, optional payment
  (same transaction), optional share.
- `set_vendor_cost(line, vendor, cost, reference, due_date, by_user) -> InvoiceLine` — posts the cost (or the
  difference) to the vendor.
- `record_payment(customer, data, allocations, by_user) -> Payment` — cash/bank/wallet/card or customer credit;
  excess to customer credit; receipt.
- `reissue_line(line, data, by_user) -> LineReissue` — research R16.
- `request_refund(lines, data, by_user) -> list[LineRefund]` · `approve_refund(refund, by_user) -> LineRefund` ·
  `reject_refund(refund, reason, by_user) -> LineRefund` — research R15.
- `pay_out_customer_refund(customer, amount, data, by_user, refund=None) -> CustomerRefundPayout`.
- `cancel_invoice(invoice, reason, vendor_charges: dict[line_id, Decimal], by_user) -> Invoice`.
- `notify_overdue_invoices(today) -> int` — notifies invoice owners only (no customer reminder); overdue is derived.
- `customer_balance(customer) -> Decimal` · `customer_credit(customer) -> Decimal`.
- `lines_for_customer(customer) -> QuerySet` · `share_link(document) -> str`.

## ledger.services
- `post(event, source, date, branch, lines: list[PostingLine], memo, by_user=None) -> JournalEntry` — raises
  `UnbalancedEntry` if Σdebit ≠ Σcredit.
- `reverse(entry, by_user, memo) -> JournalEntry`.
- `customer_ledger(customer, page)` · `vendor_lines(vendor, page)` · `balance(account_code, customer=None,
  vendor=None) -> Decimal`.
- `account_for_method(method, branch) -> Account` · `revenue_account(service_type)` ·
  `cost_account(service_type)`.
- `trial_balance(as_of) -> TrialBalance` — used by tests and `manage.py ledger_check`.
