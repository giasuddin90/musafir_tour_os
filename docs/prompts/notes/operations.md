# Operations: UI polish notes

From the `ui-polish.md` run on Operations. Read before touching cases, bookings, tasks or calendar.

## Pages done

Case list, case detail (pilot), bookings, tasks, calendar, print and public voucher. Styles in
`pages/operations.css` (`ops-*`). Not done: checklist settings (shared `settings_list`/`settings_form`).

## Patterns to reuse

- **Stage chip**: `operations/_case_stage.html` (needs `c`): outcome badge, else stage chip, else "Closed".
- **Case header**: `.ops-head` (name, then `dl.ops-head__facts`) and the `.ops-steps` stepper, vertical
  below 768px, done steps get a visually hidden "done".
- **Next step first**: `.ops-next` card at the top of the main column with the one orange button; when
  blocked it is disabled with `aria-describedby` on the hint. Reject (outline) sits before approve.
- **Checklist rows**: `.ops-doc` + `.ops-tick` (44px button, `aria-pressed`) and a header count
  "N of M verified" over `.ops-bar` (`--done` turns it green). Progress in lists: `.ops-docbar`.
- **Rare forms behind a disclosure**: `details.ops-more` with `.ops-more__toggle` (44px).
- **Summary strip**: `services.case_summary(user, service)` (one aggregate query, tested). Booking
  tiles carry `filter`/`url`/`due` from `views._stats` and become links.
- **Filters**: Sales pattern (`mf-seg` + `mf-filter` + Filters panel + chips) using
  `core.filters.filter_chips`; `views._case_filter_labels` skips the chip for the default service.
- **List → panel on phones**: PNR links go to `?selected=…#booking`; the panel has a "Back to the
  list" link (`.ops-panel__back`, hidden from xl). Rare actions (Release hold) go in `mf-menu--up`.
- **Task groups**: `views._task_bucket()` → overdue/today/tomorrow/later/done; the template uses
  `{% ifchanged bucket %}` for `.ops-group__title--<bucket>` (tested).
- **Routes**: `views._tidy_route()` always writes "DAC → DXB" (tested).
- **Vouchers** use `sales/print/_toolbar.html` with `back_url`/`back_label`.

## Decisions

- "VS-03"/"OP-02" codes replaced by plain labels; bookings order unchanged.
- Money shows paisa (`bdt`, `_bdt` 2 decimals), as in Sales.
- Open tasks list before done ones (`-status, due_at`), here and on the case page.
- Follow-ups: calendar kind labels and `constants.STAGES` are not translated; Sales and Vendors
  should move to `core.filters.filter_chips`; print toolbar could move to `includes/`.
