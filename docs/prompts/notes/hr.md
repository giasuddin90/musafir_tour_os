# HR: UI polish notes

From the `ui-polish.md` run on HR. Part 1 (People): overview, employee list (pilot), employee detail,
employee form, My HR. Part 2 (Time & pay): attendance, import, leave, payroll, payslip.

## Files and ownership

- `pages/hr.css`: part 1 rules under `/* People */`, part 2 under `/* Time & pay */`. The old rules
  at the top (`hr-person`, `hr-leave`, `hr-pay`, `hr-check`, `hr-progress`) are shared: don't change them.
- Tests: part 1 in `hr/tests/test_people_pages.py`; part 2 uses its own file. Part 1 edits only the
  overview test in `test_views.py` (leave rows no longer read "Name · Type").
- `hr/services.py` (added): `employee_summary(today)` for the list strip, `approved_leaves_on(employees,
  day)` → `{employee_id: leave}` in one query (reuse it for any "on leave" flag on a page of rows).

## Patterns to reuse

- **List page = Sales pattern**: `mf-summary` strip (figures from a service, tiles are links), `mf-tabs`
  + `mf-seg` with `mf-seg__count`, `mf-filter` (search + Filters panel), `mf-chips` from
  `core.filters.filter_chips` (see `views._employee_filter_labels`), "Showing a–b of n" line
  (`.hr-staff__range`), separate empty states for "none yet" and "filters found nothing".
- **Stacked rows below 992px**: `.hr-staff` copies the `inv-list` grid approach (thead hidden, `td`
  grid areas, `data-label` only where a value is ambiguous). Use your own prefix for other tables.
- **Person cell**: `.hr-person` + `.hr-person__avatar` (`.hr-staff__avatar--left` muted for people who
  left), name link `stretched-link` in ink, second line `.hr-staff__sub` (ink-2, 13px; not ink-3).
- **Rare inline forms**: `details.hr-more` > `summary.hr-more__toggle` (44px) + `form.hr-more__form`.
- **Partials**: `hr/_leave_row.html` (leave, show_name, decide, cancel), `_leave_balance.html`
  (`mf-bars`), `_target.html`. Compact lists `.hr-rows`; mono figures `.hr-mono`; notes `.hr-card-note`.

## Rules

- Money: always `bdt` with paisa (`৳45,000.00`); no `bdt:0` anywhere in HR. Mono, right-aligned.
- Status: `mf-chip mf-chip--{{ tones|get_item:x.status }}` (`STATUS_TONE`); `status_badge.html` has no
  attendance/leave tones and the shared CSS stays untouched.
- Dates `j M Y` ("9 Dec 2026"), short `j M` inside a row; times `H:i`; both mono in tables.
- No prototype codes in headers ("HR-01" dropped). One orange button per view; the payroll CTA stays
  `btn-dark` (prototype). Leave decisions: Decline `btn-outline-secondary btn-sm`, then Approve
  `btn-outline-secondary btn-sm` with `bi-check-lg`; neither is orange.
- Leave rows: use `hr/_leave_row.html` (title = person or type, `.hr-leave__when` ink-2 dates,
  `.hr-leave__reason` one line). No "A · B" titles. Card-head links get `hr-card-link` (44px).
## Shared changes wanted (not made): `.mf-chips__item` 32px / `__clear` 20px and `.mf-card__link` 20px on phones.

## Part 2 (Time & pay): added rules

- **Payroll run = next step first**: `.hr-next` card (eyebrow, `mf-steps` pills Calculated → Approved →
  Paid, one-sentence hint). On the run page the CTA is orange (`btn-primary`, user-approved pilot); the
  overview card keeps `btn-dark`. A paid run shows a done line, never a disabled button.
- **Irreversible action**: `details.hr-confirm` > `summary.btn` + `.hr-confirm__panel` form that says what
  happens and holds the real submit (Approve asks "Pay salaries from" there). No JS needed.
- **Tables as phone cards**: shared `mf-list-cards` + `mf-cell__main/__sub`, prefixes `hr-slips`,
  `hr-runs`, `hr-att`, `hr-leaves` set their own grid areas below 768px. Totals rows hide on phones.
- **Totals block**: `_payroll_summary.html` is a `dl.hr-sum` (net = `.hr-sum__net`, xl, mono);
  deductions ink-2 with "−", never red. The "Approving books…" note shows only on a draft.
- **Data**: `services.payroll_runs_with_totals()` (one grouped query, explicit `-month` order),
  `services.unpaid_payroll()` (pinned on the list); leave list tabs count across statuses for the search
  (`LeaveListView._searched`). Tests: `hr/tests/test_time_pay_pages.py`.
- **Payslip**: print toolbar include, `doc-parties`/`doc-facts`/`doc-lines`, net in `print-total-row`,
  `.hr-slip__draft` "Not final" note while the run isn't paid; loads `hr.css` after `print.css`.
- Name links in rows with their own controls get `min-height: var(--mf-control-height-sm)`.
- Local checks: `DB_NAME=` (empty) forces SQLite for tests and throwaway live servers; the shared
  Postgres `test_musafir` clashes when both sessions run tests.
- Shared changes wanted (part 2): move `ops-steps`/`ops-next` and `hr-confirm` into `components.css`;
  `status_badge.html` tones for declined, present, late, absent, on leave, holiday.
