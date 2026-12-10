## Investor-facing pages

- `portal.html`: own shell (no sidebar), dark header with `img/musafir-emblem-dark.png` (`ip-brand__logo`,
  40px, `alt=""` beside the name), white footer with the accounts team's phone/email. CSS lives in the
  `/* Investor portal */` block of `investments.css`, prefix `ip-`.
- Order: intro → summary (`ip-kpis`; "Profit received to date" is the focal tile `ip-kpi--focal`, full row
  on a phone, 2fr from 768px) → chart + statements side by side → investments table with an active-capital
  total in `tfoot`.
- All money and dates in mono (`ip-figure`, `ip-money`, `ip-date`). The best quarter's bar is the only
  orange in the chart. `ip-columns--dense` (more than 4 bars) hides bar amounts below 576px; amounts stay
  in each bar's `aria-label`, the year total and the statements.
- Investor wording: a run is "Issued" (approved) or "Paid", never "Approved". Badges go through
  `status_badge` (`pending` tone for Issued). The statement link says "View", not "PDF".
- `statement.html` follows the receipt share page: `sales/print/_toolbar.html` (Back + Print), the
  `company_header` include, `doc-parties` / `doc-facts`, one `doc-amount` ("Your profit share", or "Your
  share of the loss" when negative), `doc-lines` in `.table-responsive`, `print-total-row`, `doc-thanks`
  footnotes. The investor's copy adds `doc-private` (`investor_copy` from the view).
- Statement views pass `back_url` / `back_label` via `reverse()` (no hard-coded paths).
- `print.css` was not changed; everything needed already existed there.
- Open: `services.portal_summary` runs one aggregate per run (N+1) and doesn't `select_related` the
  investments; fix with the staff-side service work.

## Staff pages

- All 8 staff pages done. CSS in the `/* Staff */` block of `investments.css`, prefix `ivs-`. Pattern:
  `ivs-facts` (key facts under the title), `mf-summary.ivs-summary` + `ivs-focal` (full row on a phone,
  2fr from 768px; `--even` = three equal tiles), table card, side column. Forms reuse
  `mf-settings-form--help` + `mf-form-sec` with a help list beside them from 992px.
- Data from services, never per row: `investor_overview()` (every run's share in one grouped query) and
  `with_balances()` + `balance_rows(page)` (loan outstanding + next instalment in two queries; tested
  against `outstanding()`/`next_due()` plus a query-count test). Grouped queries `order_by()` again.
- Tables are `mf-list-cards` in `.table-responsive`; the main column beside a side card is ~590px at
  1280, so keep detail tables to 4–5 columns (put date/account/status lines in the first cell).
- Rare forms sit in a `<details>` (`ivs-add`, `ivs-calc`) that the header's orange button opens with
  `?add=1#add` / `?new=1#calc` (no JS needed). Withdraw confirms inside an `mf-menu`.
- The next step is one card with the one orange button (`ivs-next`); Recalculate is outline. Totals:
  `ivs-totals` + a `tfoot` row; losses are danger ink plus a visually hidden "Loss".
- Lists paginate by `PAGE_SIZE` (`ivs-pager`: "Showing a–b of n" + `includes/pagination.html`, 44px
  links on a phone). `portal_summary`'s N+1 is left to the portal session.
