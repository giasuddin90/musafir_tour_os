# Finance: UI polish notes

Notes from the `ui-polish.md` runs on Finance. Read this before polishing a Finance page or any other
report page (the Reports module should reuse what is listed under "Reuse for Reports").

## Pages done

- Expense list, detail, form: done in a separate run (styles in `static/css/pages/finance.css`, under
  "Expense list" / "Expense detail" / "Expense form").
- Reports (this run): `profit_loss.html` (pilot), `_pl_body.html`, `profit_loss_rows.html`,
  `expense_report.html`, `_expense_report_body.html`, `_period_form.html`, `print/profit_loss.html`,
  `print/expense_report.html`.
- Settings (money accounts, expense categories): done on the shared settings shell (below).

## Shared settings shell (every module's settings pages)

- `includes/settings_list.html` + `SettingsListView`: intro line, search in the card, the first text
  column is the row link, `is_active` is an Active/Inactive badge (`includes/active_badge.html`),
  other flags Yes/No, numbers right in mono, named empty and no-match states. Views set `intro`,
  `create_label`, `empty_text`, `empty_icon`, `search_label`; richer rows go in a `rows_template`
  partial (thead + tbody), e.g. `finance/settings/_account_rows.html`, `sales/settings/_service_rows.html`.
- `includes/settings_form.html`: 40rem form, error summary (`includes/form_error_summary.html`, also
  used by the vendor forms), Cancel then one primary button (`submit_label`), `help_template` panel
  beside it from 992px (`mf-settings-help` list), `fields_template` to pair fields
  (`mf-settings-form__pair`, `--narrow-end`).
- Pages extend `base.html` directly (front-end rule), so customise through these partials, not
  `{% extends "includes/settings_list.html" %}`.
- A list view that annotates (`Count`) must `order_by()` again: `Meta.ordering` is dropped from GROUP BY.

## Reuse for Reports

- **Period picker** (`finance/_period_form.html`): ready-made periods as `.mf-seg` links built with
  `{% querystring start=… end=… page=None %}` (other filters survive, works without JS), then a compact
  `mf-filter-bar` with From / To / Branch and an `extra_filters` include slot. Presets come from
  `finance.reports.period_presets(today)` (this month, last month, this quarter, this year); the view
  passes them as `presets`. Phone: the four presets are a 2 × 2 grid; From and To sit side by side.
- **Summary strip with a focal tile**: `mf-summary` + `.fin-net` on the one figure the page is about
  (net profit, total spent). It spans the full width on a phone and is `2fr` in a one-row grid on
  desktop; the other tiles' values drop one ramp step (`--mf-text-lg`) so the focal one leads. A loss is
  `.fin-net--loss` (danger soft/line) *and* the label says "Net loss".
- **Statement table** (`.fin-statement`): `<tbody>` per section with a `rowgroup` eyebrow row
  (`.fin-statement__group`), indented lines (`.fin-statement__line`), shaded subtotal
  (`.fin-statement__subtotal`), heavier result row (`__result`) and the final row with a 2px ink rule
  (`__net`). Deduction sections are `<tbody class="fin-statement__deduct">`: a "−" is added by CSS and
  the heading says "Less …" in words. Column headers carry their dates (`.fin-statement__dates`).
  Phone (<576px): each row becomes label + two stacked figures (this period, comparison underneath),
  so three money columns fit 360px without sideways scrolling.
- **Drill-down links inside a figure table** read as ink text and turn orange/underlined on hover and
  focus; a column of orange links drowns the figures. Build the shared query once in the view
  (`rows_query`), not per row.
- **Change against the previous period**: `finance/_change.html` (chip with arrow + visually hidden
  "up"/"down"; for spending a rise is `mf-chip--warning`, a fall `mf-chip--success`; `None` → "New").
  Profit uses a taka difference (`ProfitAndLoss.net_change`), never a percentage of a loss or zero.
- **Monthly trend without a chart library**: `.fin-months` list; each bar is an inline SVG
  (`viewBox="0 0 100 6"`, `width="{% widthratio value max 100 %}"`), colours from token classes, no
  inline style. The latest month is accent on screen, ink in print.
- **Drill-down / record lists on a phone**: `mf-list-cards` + a page class that sets
  `grid-template-areas` (see `.fin-rows`, `.exp-list`). Put `mf-list-cards` on the table only on screen
  (`{% if not print_mode %}`), because an A4 print page is narrower than 768px and would become cards.
- **Print reports**: `print.css` + the page CSS; `sales/print/_toolbar.html` (back + print button),
  `includes/company_header.html` with `doc_title`, a `doc-facts` list (period, compared with, branch,
  printed at), then the same body partial with `print_mode=True`. The total row gets
  `print-total-row` (the only orange besides the title rule). Rows don't split (`break-inside: avoid`).
  A paginated list in print says "Shows the first N of M … download the CSV".

## Decisions

- Margins (`gross_margin`, `net_margin`) are `None` without sales; the page says "No sales in this
  period" rather than showing 0%.
- The expense report print still lists only the first page of expenses (behaviour unchanged); it now
  says so and points to the CSV. Listing every expense in print is an open product decision.
- The print toolbar is included from `sales/print/_toolbar.html`. Moving it to
  `templates/includes/print_toolbar.html` (and updating the Sales print and public pages) is a follow-up.
- `templates/finance/_expense_table.html` holds the expense rows used by the report; the expense list
  still has its own copy of the same row markup. Switch the list to the partial next time it is touched.

## Dev setup gotchas

- Several dev servers run at once on this machine. Port 8000 may be another project; another session's
  server may use a scratch database (`DB_NAME=musafir_ui_scratch`). Use your own `musafir-dev-*`
  launch config on a free port.
- All local servers share the `sessionid` cookie per host (ports don't separate cookies), so a sign-in
  can be dropped while you work; sign in again.
