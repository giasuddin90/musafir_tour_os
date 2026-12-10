# Customers: UI polish notes

From the `ui-polish.md` run on Customers. Read before another list + profile split view.

## Pages done

All 10 templates. Styles in `pages/customers.css` (`cust-*` left `crm.css`; `crm-split--list-left`
stays there for the lead list). `sales/includes/customer_panel.html` is used only by the profile.

## Patterns to reuse

- **Balance per list row**: `sales.services.customer_balances(rows)` gives a page of ledger balances
  in 7 grouped queries (tests pin it to `customer_balance()`). `customers.views.with_balances()` sets
  `pane_balance` (None without `sales.view_invoice`). Rows show "৳X due", "৳X we owe" or "Settled".
- **Focal balance tile**: `mf-summary` + `.cust-balance` (spans full width on narrow columns, `2fr`
  wide ones). Overdue uses `mf-summary__item--due` and says "৳X overdue on N invoices"
  (`sales.services.customer_invoice_summary`); money owed to the customer is `.cust-balance--credit`
  (info colours) and the label says "We owe the customer".
- **Container queries**: the profile column's width depends on the sidebar and list pane, so
  `.cust-main` is an inline-size container and the strip switches layout at 40rem of column width.
- **Underline tabs** (`.cust-tabs`, `aria-current="page"`) scroll sideways, never wrap.
- **Compact record rows** (`.cust-list`, `.cust-docs`): icon tile, title link (`stretched-link`),
  meta line, aside for chips; aside drops under the title on a phone.
- **Ledger**: Charged / Paid or credited / Balance columns, "Cr" `<abbr>` for negative balances, empty
  amount cell hidden on phone cards (`td:empty`). Totals from `sales.services.ledger_totals(rows)`.
- **Irreversible action without JS**: `<details>` "Keep this record" opens a danger-tinted box that
  names what happens, with the real submit button inside (duplicates merge).
- **Passport expiry**: `customers/_passport_expiry.html` (needs `today`, `passport_warn_by` from the
  company `passport_warning_months` setting) → "Expires soon" / "Expired" chips.
- **Form sections (shared, components.css)**: `.mf-form-stack` > `.mf-card.mf-form-sec`,
  `.mf-form-sec__title` + `.mf-optional`, `.mf-form-sec__hint`, `.mf-form-grid`,
  `.mf-form-foot.mf-form-foot--sticky`, plus `includes/form_error_summary.html`.

## Decisions

- Profile: the header's list actions are outline and hidden below 992px; "Create invoice" is orange.
- Opening balance: a tile only for staff without sales access; otherwise a line in the balance tile
  and in Details.
- Follow-up: the vendor form still has its own `ven-sec`/`ven-grid`/`ven-actions`; switch it to the
  shared form-section classes next time Vendors is touched.
- Follow-up: the shared pager (`includes/pagination.html`, `pagination-sm`) is 30px tall on phones
  everywhere. Customers fixes it only in its list pane (`.cust-pane__foot .page-link`); a site-wide fix
  belongs in `components.css` with a full responsive check.
