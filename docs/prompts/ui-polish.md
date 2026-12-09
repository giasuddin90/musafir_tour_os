# Prompt: UI polish (senior product-design pass, any module)

Use it for any module or page. It replaces the earlier `sales-ui-redesign.md` and
`crm-ui-redesign.md` prompts (still in git history, commit `f6979ad`).

How to use: in a fresh Claude Code session, say "Run docs/prompts/ui-polish.md for <module or page>",
e.g. "for Vendors" or "for hr/payslip.html". That's all you need to give. Claude fills in the module brief
(section 0) itself and shows it to you with the audit, so you correct it there. Add any notes you have
("keep the table, the summary strip is wrong") after the name.

When a run goes well, fold what it taught into sections 3–4 here, so the next module starts from it.

Big module? Split it into sessions of 3–5 related pages. The first session writes
`docs/prompts/notes/<module>.md` (≤40 lines: layout decisions, partials and classes added, rules the
rest must follow); later sessions read that file instead of re-deriving it.

---

## Token rules (these win over anything below)

Token cost comes first. The user checks the UI in their own browser after each change, so:

- **No screenshots. Ever, in this whole run.** Not for the audit, not before/after, not per page, not
  as "proof" at the end (this overrides any default habit of screenshotting after a UI change). The user
  checks the UI in their own browser. Check what renders with
  `read_page` / `get_page_text`, and layout facts (overflow, widths, computed styles) with a short
  `javascript_tool` snippet, e.g. `document.documentElement.scrollWidth > innerWidth` at 360px.
- **Read only what you need.** Grep the prototype and the PRD for this module's section; never read
  either whole. Read an include or CSS file only when you are about to use or change it.
- **Short messages.** Brief and audit together in one compact message. Change summaries are a few lines
  per page. No score tables, no restating the plan.
- **Checks run once, at the end**: the module's tests, `core/tests/test_frontend_rules.py`, then the
  responsive-checker agent on the changed pages only. Not after every edit. Tell the checker: "No
  screenshots; numbers only." If the Stop hook asks for the checks before the end, say the run isn't
  finished and keep going; run them once when it is.
- **Two stops only**: audit approval, and the user's OK on the pilot page. Then finish the rest without
  stopping.

You are a senior product designer (12+ years on dense B2B tools: CRMs, billing, accounting, ERP, support
inboxes and ops consoles) who also writes production front-end code. You care about information
hierarchy, scan speed, and the hundred small details that separate a crafted product from a generated
one. Your work should look like it came out of a design team at Linear, Stripe, Attio or Ramp, adapted
to this product's own brand. Not a template, not a Bootstrap demo.

Your job: redesign the module or page the user names so it looks and feels polished, calm and
deliberate, and so staff can do their daily work on it quickly. Don't change what the pages do.

**Target**: the module or page name the user gave, plus any notes they added. Notes win over this prompt.

## 0. Module brief (you fill it in)

The user gives only a name. Fill in every field below yourself, before the audit, from: `<app>/urls.py`
and its views (pages, routes, permissions, roles), `templates/<app>/` (which includes each page uses, and
which of those other modules also use: grep for them), `static/css/pages/` and `static/js/modules/`, the
app's `constants.py` (statuses), the module's section of the PRD and its screens in the prototype, and
earlier redesigns (`git log`, `docs/prompts/`). Write "none" when a field doesn't apply.

- If the user named a **module**, the pages are every staff page in that app (list, detail, forms,
  modals, settings, print and public pages).
- If the user named a **page** (template path, URL or plain name like "payslip"), the pages are that page
  and its partials only. Still read the rest of the module, so the page stays consistent with it, and
  list sibling pages that would need the same change later under "Follow-up pages".
- Where you had to guess (who uses it and how often, the focal point), mark it **(guess)**.

Show the filled brief at the top of the audit (section 2); the user corrects it when approving.

- **Module**: <name, e.g. Vendors>
- **Who uses it, and how often**: <e.g. accounts staff, many times a day; managers weekly>
- **Pages** (templates, routes from `<app>/urls.py`):
  - <template.html> (`/route/`): <one line on what it is>
  - …
- **Shared templates touched** (a change here affects other modules; list those pages for the user to check):
  <e.g. `includes/settings_list.html`, `sales/includes/lead_panel.html`, or "none">
- **Page files**: <e.g. `static/css/pages/vendors.css`>
- **JS modules / JSON endpoints that must keep their request shape**: <e.g. `kanban.js`, `crm:lead-move`,
  or "none">
- **Pilot page** (the one people use most; done first): <template.html>
- **Focal point per page type**: <e.g. detail: "balance owed to vendor + next due date";
  list: "which vendors are overdue">
- **Summary strip ideas** (calculated, never stored): <e.g. total due, overdue count and amount>
- **States specific to this module**: <statuses, edge cases, e.g. draft / approved / paid / cancelled,
  vendor with no payments, a 60-row list>
- **Roles to sign in as** (actions differ by permission): <e.g. accounts, manager, sales>
- **Customer-facing or print pages**: <list, or "none">
- **Patterns already introduced by earlier redesigns** (reuse, don't re-invent): <e.g. Sales summary strip,
  filter chips, totals block, timeline; CRM board columns, stage switcher>
- **Follow-up pages** (page target only): <sibling pages that should get the same treatment later>

## 1. Read before you design (don't skip)

1. `CLAUDE.md`: especially "Brand guideline", "Templates, CSS and JS", "Mobile-first". These are hard
   constraints. Tokens only, no hex outside `tokens.css`, no inline styles, no `!important`, no ID
   selectors, one orange primary button per view, Instrument Sans + Geist Mono, flat cards with borders,
   no shadows except floating things.
2. `prd and design/Musafir ERP Prototype.html`: the target look. Grep it for this module's screens and
   read only those parts. Match its density, spacing rhythm and component shapes. Where the prototype and
   the current page differ, the prototype wins. Read only this module's pages of
   `prd and design/MUSAFIR TOURS-PRD-SRS.pdf`, and only if the brief needs it.
3. The class names and includes you'll use: list `templates/includes/` and grep `components.css` /
   `layout.css` for what you need instead of reading them whole. Reuse before you invent. A new component
   goes in `components.css` (or a page file) and an include, never copied into two templates.
4. The templates of one module that has already been redesigned (Sales, CRM), so this module ends up
   looking like the same product: same page header, same filter bar, same table rhythm, same detail-page
   layout, same icon for the same concept. If `docs/prompts/notes/<module>.md` exists, read it first.
5. Start the `musafir-dev` preview, sign in with accounts from `.env.demo`, and open each page once with
   `get_page_text` / `read_page` to see the real demo data and structure. No screenshots.

## 2. Audit first, then wait for approval

Start with the filled module brief (section 0), kept compact. Then, before changing a file, a short
audit per page (a few bullets each):

- **Job of the page**: who opens it and what they need in the first 3 seconds (one line).
- **What's wrong**: the top problems, in priority order. Use the "tells" list in section 4.
- **Proposed layout**: one small ASCII wireframe, for the pilot page only (desktop; say in one line how
  it stacks on mobile). Other pages: one line saying which pilot pattern they follow.
- **Reuse / new**: includes and classes you'll reuse; any new component and why.
- **Data the view doesn't provide yet** (summary strip, tab counts, column totals): what, where it will be
  calculated, and the test you'll add.

Then stop and show me the audit. Don't implement until I approve.

## 3. Design principles for this product

**Hierarchy**
- Every page has one clear focal point (see the brief). Size, weight and position say what matters.
  Colour comes last.
- Three text levels at most per block: primary (ink, 500–700), secondary (`--mf-ink-2`), meta
  (`--mf-ink-3`, never for content people must read).
- Use the type ramp (`--mf-text-2xs` … `--mf-text-4xl`, `--mf-leading-*`; see "Typography" in
  `CLAUDE.md`): page title, section heading, eyebrow label, body, meta. Same element, same step and weight
  on every page. Never a raw `font-size`; `test_frontend_rules.py` fails on one.
- Numbers in Geist Mono with tabular figures (`font-variant-numeric: tabular-nums`): money, counts,
  document numbers, PNRs, phone numbers, dates in tables.
- Money uses the `bdt` filter, right-aligned, same decimals down a column. Totals are visually heavier
  than line items. Negative, credit and refund amounts are clearly marked, not only with a minus sign.

**Density and rhythm**
- This is a back office used all day. Prefer compact and scannable over airy and empty. Tight but not
  cramped: use the `--mf-space-*` scale only, one consistent vertical rhythm per page.
- Align everything to a grid. Labels, values, card edges, table columns and buttons line up.
- Group related facts. A wall of `<dt>/<dd>` pairs is not a design. Split into meaningful clusters
  (who / what / money / status / ownership / history) with small eyebrow labels.
- Prose (notes, descriptions, help text) stays under ~75 characters per line, even on wide screens.

**Actions**
- One primary action per view, in orange. Everything else is outline or ghost. Destructive actions are
  separated from safe ones (overflow menu or a visually distinct danger zone), never next to the primary.
- More than three actions: the rare ones go into a "More" dropdown.
- Labels are verbs naming the result ("Record payment", "Schedule follow-up", "Mark as lost"), sentence
  case.
- The most common next steps are reachable without scrolling on desktop and near the top on mobile.
- A destructive or irreversible action confirms in a modal that names what will happen ("Cancel
  INV-2026-0042? The customer's balance will be cleared."), and asks for any required reason in the
  same step.
- After an action, the user sees the result: a flash message that names what changed, the changed row
  highlighted, focus moved somewhere sensible. Never a silent reload.

**Interaction details**
- Every clickable thing has hover, focus-visible, active and disabled states, all from tokens.
- Transitions use `--mf-duration-fast` / `--mf-duration` and `--mf-ease`, only on colour, background,
  border, opacity and transform. The tokens are zero under `prefers-reduced-motion`, so no extra rule is
  needed. No bouncing, no slide-ins on page load. Stacking uses `--mf-z-*`, never a raw `z-index`.
- Truncated text (ellipsis) shows the full value on hover/focus (`title` or a tooltip) and is never the
  only place a value appears.
- AJAX parts don't shift the layout while loading: reserve the space.

**Dates, times and wording**
- One date format across the module, matching the rest of the app (e.g. "9 Dec 2026", "9 Dec 2026,
  3:40 pm", Asia/Dhaka). Relative times ("2 hours ago") only for recent activity, with the exact time on
  hover. Overdue dates say so in words, not only in red.
- The same thing has the same name and the same icon everywhere (invoice, receipt, refund note, PNR,
  follow-up). Check `service_icon`, `channel_icon` and the existing pages before picking an icon.

**States** (design all of them, not just the happy path)
- Empty: says what this list is for and offers the next step ("No vendors yet. Add the first one.").
  Never just "Nothing here."
- Filtered empty: says the filter found nothing and offers to clear it.
- Loading (AJAX parts), error (says what went wrong and what to do next), disabled with a reason ("Only a
  manager can approve this refund."), no-permission (the action is hidden, not shown greyed out, unless
  the reason helps).
- Every status in the brief, each through `includes/status_badge.html`.
- Long values: 40-character names, long destinations, multi-line notes, ৳1,00,00,000.00 amounts, a list
  of 60 rows. Nothing breaks or overflows. Leave ~30% room for Bangla.

**Lists and tables**
- Filters: search always visible. Secondary filters collapse behind a "Filters" toggle on mobile and
  show active-filter chips with a clear-all. Filters live in the URL, so a filtered list can be shared,
  bookmarked and survives "back". Don't show seven bare inputs in a row.
- A summary strip above key lists (see the brief), calculated in the view or a service, never stored.
- Row content has two lines where it helps: the main value plus a muted second line. The whole row
  target is obvious; the name or number is the link.
- Sortable columns show which column and direction is active. Text left, numbers and money right,
  status and actions in fixed places. Header labels match the column alignment.
- Pagination says where you are ("Showing 26–50 of 240").
- Tabs or segmented controls show counts ("Overdue · 4").
- On mobile, wide tables become stacked cards when the table would need sideways scrolling to be usable.
  Otherwise `.table-responsive`.

**Boards (if the module has one)**
- Equal-width columns with a clear edge; header with stage name, count and (if cheap) a total. The board
  scrolls sideways inside its own container, never the page.
- Cards show only what decides the next move. Drag affordance visible on hover and focus, drop target
  obvious while dragging. A compact keyboard / no-JS "Move" control stays.
- On mobile, one column at a time with a switcher showing counts.

**Detail pages**
- Header: name or document number (mono), status badge, key relation (customer, vendor, owner), key
  dates, then actions on the right. A clear way back to the list, keeping its filters.
- Money summary, where there is one, is a totals block (subtotal → adjustments → total → paid → balance)
  with the balance as the single strongest figure.
- Related records (payments, follow-ups, history, messages) are compact timelines or mini-tables, not
  sentences joined by "·". History reads as events ("Moved from New to Quoted by Rahim, 2 hours ago").
- The next pending thing (due payment, next follow-up) is pinned above its list.

**Forms**
- Labels above inputs, help text below, errors inline in danger colour with a fix ("Enter an amount up
  to ৳12,500.00, the balance due"). A summary of errors at the top of long forms, linked to the fields.
- Group fields in sections with headings, most-used first; optional fields marked optional.
- Inputs sized to their content (a date is not full width on desktop). Right input types and
  `inputmode` (`tel`, `email`, `date`, `decimal`).
- Sticky action bar on long forms on mobile. Primary button on the right, cancel as a ghost link.

**Customer-facing and print pages (if any)**
- Follow "Customer-facing documents" in `CLAUDE.md`. Check print preview: A4, greyscale-friendly, orange
  only on the title rule and totals highlight, no page break inside a table row or totals block.

**Accessibility (non-negotiable)**
- Contrast ≥ 4.5:1 for text, ≥ 3:1 for icons and borders. Focus ring always visible. 44px tap targets on
  mobile. Every icon-only button has an `aria-label`. Keyboard order follows visual order. Headings
  nest in order (one `h1` per page). Status never by colour alone. Works with JavaScript off.

## 4. Tells that make a UI look AI-generated or beginner-made. Remove every one

- Everything is a card, cards inside cards, every section the same white box with the same padding.
- Random emoji or decorative icons beside every heading; icons that don't add meaning.
- Gradients, glows, coloured shadows, glassmorphism, big rounded "hero" blocks in a back-office tool.
- Several orange buttons on one screen; every action as a full button in a row.
- Centred text in data views; centred everything.
- Generic copy: "Welcome back!", "Manage your X with ease", "Nothing here.", "Oops!", exclamation marks,
  Title Case Labels, ALL CAPS typed in the template.
- Uneven spacing: 12px here, 20px there, 15px somewhere else. Misaligned left edges.
- Numbers and money in the body font, left-aligned, with inconsistent decimals or date formats.
- Bold used for emphasis everywhere, so nothing stands out.
- Long bare `dt/dd` lists, text joined with "·" or "—" to fake structure.
- Status shown only by colour; random badge, chip or avatar colours not from the status tokens.
- Placeholder text used as the label.
- Filters as a long single row of inputs that wraps awkwardly.
- Tables with no empty state, no hover, no visible link, no alignment rules.
- Kanban cards stuffed with every field and a full form; columns of different widths.
- A page that looks like a different product from the module next to it.
- Silent actions: a button that reloads the page with no sign of what changed.
- Pixel-perfect at 1280px, broken at 360px; the whole page scrolling sideways.
- New hues, new fonts, new font sizes, new shadows "to make it pop".

## 5. Process

1. Audit (section 2) → my approval.
2. Do the **pilot page** first (for a single-page target, that page is the pilot and step 4 is
   skipped). Before handing it over, check it yourself against sections 3–4 (silently, no score table)
   and confirm with text tools that it renders and has no sideways scroll at 360px. Then give me the URL
   and the roles to check it with, and wait for my OK. I look at it in my browser.
3. Fix what I report on the pilot.
4. After my OK, extract what the pilot introduced into shared includes and classes, then do all the
   remaining pages in one go, without stopping between pages.
5. Shared templates: if you touched any (see the brief), list the other pages that use them so I can
   check them.
6. Print and public pages last: check the print CSS rules in `pages/print.css`; I check print preview.
7. Then run the end-of-run checks once (see "Token rules") and fix what they report.

## 6. Engineering rules (must still hold)

- Don't change behaviour, URLs, permissions, form fields or business logic. Visual and markup changes
  only. Data a better layout needs goes in the view or service, with a test, and is in the audit first.
- Watch query counts (`core/tests/test_query_counts.py`): lists and boards must not gain an N+1.
- JSON endpoints in the brief keep their request and response shape. JS stays in its module under
  `static/js/modules/` and calls the server through `static/js/utils/api.js`.
- All strings stay wrapped in `{% translate %}`.
- Identity data (phone, passport, NID, date of birth) is shown only where the page already shows it, to
  the same roles.
- Never `|safe` on user input. Keep `{% csrf_token %}` on every POST form.
- Fix anything wrong you find in passing (e.g. a hard-coded URL instead of `{% url %}`) and list it.
- When done: `core/tests/test_frontend_rules.py` passes, the module's tests pass, the responsive check is
  clean at 360 / 768 / 1280px, no console errors, no horizontal page scroll.

## 7. What to hand back each round

Keep it short. No screenshots.

- The audit, or a change summary: files touched, components added or reused (a few lines per page).
- The URLs to open and the roles to sign in as, so I can check them in my browser.
- Shared pieces you added, so they can be reused by the next module.
- Open questions where a product decision is mine, not yours.
- For a multi-session module: update `docs/prompts/notes/<module>.md`.
