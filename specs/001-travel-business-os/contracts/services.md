# Contract: Cross-App Service Functions (Release 1)

Constitution I: an app may use another app **only** through that app's `services.py`. Views never import
another app's models. Signatures are typed; all money is `Decimal`; multi-step writes run in
`transaction.atomic()`. Errors are raised as subclasses of `core.exceptions.DomainError` with a stable `code`
(used by [ajax.md](ajax.md)).

## core.services
- `next_document_number(doc_type: str, branch: Branch, on: date) -> str` — gapless, row-locked.

## users.services
- `visible_scope(user: User, module: str) -> DataScope` — own/team/branch/company + resolved user ids/branch.
- `team_user_ids(user: User) -> set[int]` — self + all reports (cached per request).
- `reset_password(target: User, new_password: str, by_user: User) -> None` — super admin only; ends the
  target's sessions; audits `PASSWORD_RESET` without the password.
- `register_failed_sign_in(email, ip) -> bool` / `is_sign_in_locked(email, ip) -> bool` — 10 failures in
  15 minutes locks for 15 minutes.
- `can_deactivate(user) -> list[str]` — blocking reasons (open leads, follow-ups).

## company.services
- `get_settings() -> CompanySettings` (cached) · `get_profile() -> CompanyProfile`.
- `render_template(key, channel, context: dict) -> RenderedMessage`.

## audit.services
- `record(actor, action, target, changes: dict | None = None, request=None) -> None`.

## customers.services
- `find_matches(phone=None, email=None, passport=None, nid=None, whatsapp_id=None, psid=None) -> MatchResult`
  (`customer | None`, `conflict: bool`, `matched_on`).
- `get_or_create_from_contact(contact: ContactInfo, owner, branch) -> tuple[Customer, bool]` — flags conflicts.
- `merge_customers(survivor, duplicate, by_user) -> Customer`.
- `has_consent(customer, channel) -> bool` · `record_consent(customer, channel, status, source, by_user=None)`.
- `customers_with_passport_expiring(within_months: int) -> QuerySet`.
- `service_history(customer) -> list[ServiceHistoryRow]` — invoice lines grouped by service + status (calls
  `sales.services`).

## crm.services
- `ingest_inbound_message(msg: InboundMessage) -> Lead | None`.
- `create_manual_lead(data, by_user) -> Lead`.
- `assign_lead(lead, by_user=None, user=None) -> Lead` — rules or explicit user.
- `reassign_unanswered_leads(now) -> int`.
- `move_stage(lead, to_stage, by_user, loss_reason=None, note="") -> Lead`.
- `on_quotation_sent(lead_id) / on_invoice_issued(lead_id)` — automatic stage moves.
- `send_follow_up_reminders(now) -> int` · `mark_overdue_follow_ups(now) -> int`.

## messaging.services
- `send_to_customer(customer, template_key, context, context_object=None, *, purpose) -> OutboundMessage`.
- `reply(customer, channel, text, by_user) -> Interaction`.
- `log_interaction(customer, lead, channel, direction, body, author=None) -> Interaction`.
- `timeline(customer, page) -> Page[Interaction]`.

## inventory.services
- `create_from_purchase(purchase) -> InventoryItem`.
- `reserve_for_sale(item_id, quantity, invoice_line) -> None` — row lock; raises `InsufficientInventory`.
- `release_from_cancellation(invoice_line) -> None`.

## vendors.services
- `record_purchase(data, by_user) -> VendorPurchase` — creates inventory + journal entry atomically.

## sales.services
- `create_quotation(...)`, `send_quotation(quotation, channels, by_user)`, `accept_option(quotation, option)`,
  `reissue_quotation(quotation, by_user) -> Quotation`.
- `convert_to_invoice(quotation, by_user) -> Invoice` — refuses `EXPIRED` (`QUOTATION_EXPIRED`).
- `price_cart(customer, lines, by_user) -> PricedCart` — discount limit, VAT snapshot, totals.
- `issue_invoice(invoice, by_user) -> Invoice` — number, VAT snapshot, inventory, journal, lead → WON (atomic).
- `record_payment(data, allocations, by_user) -> Payment` — allocations, receipt, journal, invoice statuses (atomic).
- `pos_checkout(cart, payment_data, by_user) -> tuple[Invoice, Payment]` (atomic).
- `issue_credit_note(invoice, amount, reason, restore_inventory, by_user) -> CreditNote` (atomic).
- `create_opening_balance(customer, direction, amount, as_of, note, by_user) -> OpeningBalance` (atomic).
- `flag_overdue_invoices(today) -> int`.
- `customer_balance(customer) -> Decimal` · `invoice_lines_for_customer(customer) -> QuerySet`.
- `share_link(document) -> str` — signed public URL.

## ledger.services
- `post(source, date, branch, lines: list[PostingLine], memo, by_user=None) -> JournalEntry` — raises
  `UnbalancedEntry` if Σdebit ≠ Σcredit.
- `reverse(entry, by_user, memo) -> JournalEntry`.
- `customer_ledger(customer, page) -> Page[LedgerRow]` (with running balance).
- `account_for_payment_method(method, branch) -> Account`.
