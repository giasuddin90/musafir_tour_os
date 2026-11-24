# Contract: Cross-App Service Functions (Release 1)

Constitution I: an app may use another app **only** through that app's `services.py`. Views never import
another app's models. Signatures are typed; all money is `Decimal`; every money function runs in one
`transaction.atomic()` block, locks the rows it changes (`select_for_update()`) and writes an audit entry.
There is no journal to post to: invoice and line totals, statuses, customer and vendor balances, expense totals
and the profit & loss are all derived ([data-model.md](../data-model.md)), so no service recalculates or stores
them. Errors are subclasses of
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
- `get_or_create_from_contact(contact, owner, branch) -> tuple[Customer, bool]` — flags conflicts; `owner`
  may be None (unassigned inbound contact).
- `add_document(customer, file, doc_type, traveller=None, by_user) -> CustomerDocument` — same validation as
  the upload view; used by "Save to documents".
- `merge_customers(survivor, duplicate, by_user) -> Customer`.
- `has_consent(customer, channel) -> bool` · `record_consent(customer, channel, status, source, by_user=None)`.
- `customers_with_passport_expiring(within_months) -> QuerySet`.
- `create_opening_balance(customer, direction, amount, as_of, note, by_user) -> CustomerOpeningBalance`.
- `service_history(customer) -> list[ServiceHistoryRow]` — calls `sales.services.lines_for_customer`.
- `due_for_repeat(service_type, travel_month, user) -> list[RepeatRow]` — calls
  `sales.services.repeat_candidates` and adds owner and consent per channel (FR-029).

## crm.services
- `ingest_inbound_message(msg) -> Lead | None` · `create_manual_lead(data, by_user) -> Lead`.
- `assign_lead(lead, by_user=None, user=None) -> Lead` · `reassign_unanswered_leads(now) -> int` (skips
  unassigned leads, which have no SLA timer).
- `take_conversation(conversation, user) -> Lead | None` — assigns the conversation's open lead (and the
  customer, if unowned) to `user`; needs `messaging.view_unassigned_conversation`; `ALREADY_ASSIGNED` (409) if
  someone took it first (row lock).
- `move_stage(lead, to_stage, by_user, loss_reason=None, note="") -> Lead`.
- `on_invoice_confirmed(lead_id) -> None` — moves the lead to WON.
- `send_follow_up_reminders(now) -> int` · `notify_overdue_follow_ups(now) -> int` (notifies only; overdue is derived).

## messaging.services
- `send_to_customer(customer, template_key, context, context_object=None, *, purpose) -> OutboundMessage`.
- `share_document(customer, document, channels, by_user) -> list[OutboundMessage]` — invoice / receipt /
  refund note signed link.
- `reply(customer, channel, text, by_user) -> Interaction` — timeline shortcut: finds the customer's
  conversation on that channel and calls `reply_in_conversation`. · `log_interaction(...)` (calls, notes) ·
  `timeline(customer, page)` (includes conversation messages and notes, date order).
- **Conversations inbox (FR-019a–FR-019h, research R25)**:
  - `get_or_create_conversation(account, contact_id, contact_name) -> Conversation` — row-locked.
  - `inbox(user, filters, page) -> Page[ConversationRow]` — `visible_to(user)` + `with_inbox_fields(user)`;
    filters: channel, unread, mine, unassigned, lead stage, `q` (name, phone, message text).
  - `conversation_messages(conversation, user, after_id=None, limit=50) -> list[Interaction]` — oldest→newest
    by `occurred_at`; prefetches attachments, author and outbound status.
  - `mark_read(conversation, user, at) -> None` · `unread_total(user) -> int`.
  - `reply_in_conversation(conversation, by_user, *, text="", file=None, template_key=None,
    template_params=None) -> Interaction` — rules in [providers.md](providers.md#reply-rules-messagingservicesreply_in_conversation--fr-019c-fr-019d);
    errors `REPLY_WINDOW_CLOSED`, `TEMPLATE_UNSUPPORTED`, `CONSENT_WITHDRAWN`, `EMPTY_REPLY`, `FILE_INVALID`.
  - `retry_reply(interaction, by_user) -> Interaction` — FAILED only; else `NOT_FAILED`.
  - `add_note(conversation, by_user, text) -> Interaction` — INTERNAL, never sent.
  - `save_attachment_to_vault(attachment, doc_type, traveller, by_user) -> CustomerDocument` — calls
    `customers.services.add_document`; `ALREADY_SAVED` if saved before.
  - `apply_delivery_status(status: DeliveryStatus) -> int` · `apply_inbound_change(msg) -> Interaction | None`
    (echo, edit, delete — [webhooks.md](webhooks.md)).
  - `set_presence(conversation, user, typing: bool) -> None` · `presence(conversation, exclude=user) ->
    list[PresenceRow]` — 30-second keys in the Django cache; nothing stored in the database.

## vendors.services
- `create_vendor(data, opening_balance=None, by_user) -> Vendor` — saves the optional opening balance.
- `record_vendor_payment(vendor, data, allocations, by_user) -> VendorPayment`.
- `settle_vendor_refund(refund, mode: "RECEIVED" | "ADJUSTED", data, by_user) -> LineRefund`.
- `vendor_balance(vendor) -> VendorBalance` (owed, pending refunds) — sum of the research R17 rows.
- `vendor_ledger(vendor, page) -> Page[LedgerRow]` — the R17 rows, date-ordered, running balance.
- `dues(vendor=None, within_days=None) -> list[DueRow]`.
- `alert_vendor_dues(today) -> int`.

## sales.services
- `price_invoice(customer, lines, by_user) -> PricedInvoice` — no writes; discount limit; VAT setting.
- `save_draft(data, by_user, invoice=None) -> Invoice`.
- `confirm_invoice(invoice, by_user, *, send_via=None, payment=None) -> tuple[Invoice, Payment | None]` —
  number, VAT snapshot, lead → WON, optional payment (same transaction), optional share.
- `set_vendor_cost(line, vendor, cost, reference, due_date, by_user) -> InvoiceLine` — sets or corrects the cost;
  the change is audited and every ledger and the P&L read the new value.
- `record_payment(customer, data, allocations, by_user) -> Payment` — cash/bank/wallet/card or customer credit;
  excess to customer credit; receipt.
- `reissue_line(line, data, by_user) -> LineReissue` — research R16.
- `request_refund(lines, data, by_user) -> list[LineRefund]` · `approve_refund(refund, by_user) -> LineRefund` ·
  `reject_refund(refund, reason, by_user) -> LineRefund` — research R15.
- `pay_out_customer_refund(customer, amount, data, by_user, refund=None) -> CustomerRefundPayout`.
- `cancel_invoice(invoice, reason, vendor_charges: dict[line_id, Decimal], by_user) -> Invoice`.
- `notify_overdue_invoices(today) -> int` — notifies invoice owners only (no customer reminder); overdue is derived.
- `customer_balance(customer) -> Decimal` · `customer_credit(customer) -> Decimal` ·
  `customer_ledger(customer, page) -> Page[LedgerRow]` — research R18 rows, date-ordered, running balance.
- `lines_for_customer(customer) -> QuerySet` · `share_link(document) -> str`.
- `repeat_candidates(service_type, travel_month: date, user) -> QuerySet[RepeatRow]` — customers with a
  CONFIRMED line of that type (not refunded) whose travel date falls in that month, latest such line per
  customer, scoped by `visible_to(user)` (FR-029).
- `sales_figures(start, end, branch=None) -> SalesFigures` — sales and vendor costs by service type, VAT
  collected and the vendor-cost-missing count, by the research R23 source table (no writes).
- `sales_figure_rows(figure, service_type, start, end, branch=None) -> QuerySet[FigureRow]` — the rows behind one
  figure, for the P&L drill-down; their sum equals the figure.
- `line_for_expense(line_id, user) -> InvoiceLine` — a line on a CONFIRMED invoice inside the user's scope, or
  `DomainError("LINE_NOT_LINKABLE")`.

## finance.services
- `money_account_for(account_id, method, branch) -> MoneyAccount` — active, allowed for the branch, kind matches
  the method, else `DomainError("ACCOUNT_METHOD_MISMATCH")`; used by sales and vendors when saving payments,
  payouts and vendor refunds.
- `record_expense(data, receipt=None, by_user) -> Expense` — validates category/account, optional
  `sales.services.line_for_expense()`, issues `EXP-…`, saves, audits.
- `possible_duplicate_expenses(spent_on, amount, category, payee, exclude=None) -> QuerySet[Expense]`.
- `update_expense(expense, data, by_user) -> Expense` · `delete_expense(expense, by_user)` (soft) ·
  `restore_expense(expense, by_user)` — all audited.
- `linked_expense_total(line_ref="pk") -> Subquery` — Σ amount of non-deleted expenses linked to the outer
  invoice line; used by the `InvoiceLine` profit annotation (FR-059).
- `expense_report(start, end, user, *, branch=None, category=None, account=None, owner=None) -> ExpenseReport` —
  per-category totals + share + change against the comparison range (research R23), last-12-month totals,
  paginated rows; scoped by
  `visible_to(user)`.
- `profit_and_loss(start, end, user, *, branch=None) -> ProfitAndLoss` — current and comparison range: sales and
  vendor costs by service type (from `sales.services.sales_figures`), gross profit, expenses by category, net
  profit, VAT note, vendor-cost-missing warning. Requires `finance.view_profit_loss`.
- `profit_and_loss_rows(figure, key, start, end, user, *, branch=None) -> Page[FigureRow]` — drill-down.
- `to_csv(report) -> Iterator[str]` — CSV rows (UTF-8 BOM) with the filters first.
