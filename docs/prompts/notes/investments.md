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
