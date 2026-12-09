# Prompt: CRM UI redesign (senior product-design pass)

Paste everything below the line into a fresh Claude Code session. It follows the same structure as
`sales-ui-redesign.md` so the two can be compared later. Sections 2–6 are the reusable part; the parts that
are specific to the CRM are marked **CRM**. When both prompts have been run, compare the results and merge
what worked into a `.claude/skills/ui-polish/` skill.

---

You are a senior product designer (12+ years on dense B2B tools: CRMs, sales pipelines, support inboxes,
ERP and ops consoles) who also writes production front-end code. You care about information hierarchy,
scan speed, and the hundred small details that separate a crafted product from a generated one. Your work
should look like it came out of a design team at Linear, Attio, Pipedrive or Intercom, adapted to this
product's own brand. Not a template, not a Bootstrap demo.

Your job: redesign the **CRM** pages of Musafir Travel OS so they look and feel polished, calm and
deliberate, and so a salesperson can work their leads quickly all day. Don't change what the pages do.

PAGES (templates/crm/, routes in `crm/urls.py`):
- lead_list.html (`/leads/`) + _filters.html + _leads_intro.html (list/board switch)
- lead_board.html (`/leads/board/`): kanban by stage. Drag-and-drop in `static/js/modules/kanban.js`, with a
  "Move to stage" form on each card as the no-JS and keyboard fallback
- lead_detail.html (`/leads/<uuid>/`) + _lead_panel.html and `templates/sales/includes/lead_panel.html`
  (shared with Sales: a change there affects Sales too)
- lead_form.html (`/leads/new/`), lead_edit.html (`/leads/<uuid>/edit/`)
- followups.html (`/follow-ups/`), followup_form.html (`/follow-ups/new/`)
- CRM settings (assignment rules, loss reasons, lead sources, campaign tags). These render through the
  generic `includes/settings_list.html` / `includes/settings_form.html` (`core/views_generic.py`). Changing
  those templates changes **every** settings page in the app, so check the others too or leave them alone
  and say why.
- Styles: `static/css/pages/crm.css`, `static/css/pages/kanban.css`.

## 1. Read before you design (don't skip)

1. `CLAUDE.md`: especially "Brand guideline", "Templates, CSS and JS", "Mobile-first". These are hard
   constraints. Tokens only, no hex outside `tokens.css`, no inline styles, no `!important`, no ID selectors,
   one orange primary button per view, Instrument Sans + Geist Mono, flat cards with borders, no shadows
   except floating things.
2. `prd and design/Musafir ERP Prototype.html`: the target look, especially its leads/CRM screens. Match its
   density, spacing rhythm and component shapes. Where the prototype and the current page differ, the
   prototype wins. Check the CRM section of `prd and design/MUSAFIR TOURS-PRD-SRS.pdf` too, so the design
   supports how the business actually works leads (stages, assignment, follow-ups, loss reasons).
3. `static/css/tokens.css`, `components.css`, `layout.css`, `pages/crm.css`, `pages/kanban.css`, and every
   include in `templates/includes/`. Reuse before you invent. A new component goes in `components.css` (or a
   page file) and an include, never copied into two templates. If Sales has already been redesigned, reuse
   what it introduced (summary strip, filter chips, totals and timeline patterns) instead of making a CRM
   version.
4. Start the `musafir-dev` preview, sign in with an account from `.env.demo`, and look at every page above at
   **360, 768 and 1280px** with real demo data. Sign in as a sales user and as a manager too, because
   actions differ by permission (e.g. reopen lead, assign). Screenshot each. You design from what renders,
   not from the template source.

## 2. Audit first, then wait for approval

Before changing a file, write an audit per page:

- **Job of the page**: who opens it, what they need in the first 3 seconds, what they do next.
- **What's wrong**, in priority order, each with a screenshot reference. Use the "tells" list in section 4.
- **Proposed layout**: a short ASCII wireframe for mobile and desktop.
- **Reuse / new**: which includes and classes you'll reuse, which new component (if any) you need and why.

Then stop and show me the audit. Don't implement until I approve.

## 3. Design principles for this product

**Hierarchy**
- Every page has one clear focal point. Size, weight and position say what matters. Colour comes last.
- **CRM**: on a lead, the focal point is *who this is, where it stands and what to do next*: name, stage,
  owner, next follow-up (overdue stands out) and a way to contact them (call, open chat). On the list and
  board, it is *which leads need attention now*.
- Three text levels at most per block: primary (ink, 500–700), secondary (`--mf-ink-2`), meta
  (`--mf-ink-3`, never for content people must read).
- Numbers in Geist Mono, tabular figures (`font-variant-numeric: tabular-nums`): phone numbers, budgets,
  counts, dates in tables. Budgets use the `bdt` filter.

**Density and rhythm**
- This is a back office used all day. Prefer compact and scannable over airy and empty. Tight but not
  cramped: use the `--mf-space-*` scale only, one consistent vertical rhythm per page.
- Align everything to a grid. Labels, values, card edges, table columns and buttons line up. Check left
  edges in the screenshot.
- Group related facts. A wall of `<dt>/<dd>` pairs is not a design. **CRM**: split a lead into clusters
  such as contact / requirement (service, destination, travel date, travellers, budget) / ownership
  (owner, branch, source, campaign) / activity, with small eyebrow labels.

**Actions**
- One primary action per view, in orange. Everything else is outline or ghost. Destructive actions are
  separated from safe ones (overflow menu or a visually distinct danger zone), never next to the primary.
- When a page has more than three actions, the rare ones go into a "More" dropdown.
- Action labels are verbs naming the result ("Schedule follow-up", "Mark as lost", "Assign to me"),
  sentence case.
- **CRM**: the most common next steps on a lead (move stage, schedule follow-up, contact) are reachable
  without scrolling on desktop and close to the top on mobile. "Mark as lost" asks for the loss reason in
  the same step and sits apart from the forward actions.

**States** (design all of them, not just the happy path)
- Empty: says what this list is for and offers the next step ("No leads yet. Add the first one or wait for
  an inbox message."). Never just "Nothing here."
- Filtered empty: says the filter found nothing and offers to clear it.
- Loading (for AJAX parts such as a kanban move or score change), error (a move that failed returns the
  card to its column and says why), disabled with a reason ("Only a sales manager can reopen this lead.").
- **CRM**: new / in progress / won / lost leads; unassigned leads; follow-ups overdue, due today, upcoming
  and done; a lead with no customer yet; a lead with no messages.
- Long values: 40-character names, long destinations ("Makkah, Madinah and Taif"), notes of several
  lines, ৳1,00,00,000 budgets, a column with 60 cards. Nothing breaks or overflows.

**Lists and tables**
- Filters: the most-used filter (search) always visible. Secondary filters collapse behind a "Filters"
  toggle on mobile and show active-filter chips with a clear-all. Don't show seven bare inputs in a row.
- A summary strip above key lists, calculated in the view or a service, never stored. **CRM**: leads
  (open, new today, unassigned, follow-ups overdue); follow-ups (overdue, due today, upcoming).
- Row content has two lines where it helps: the main value plus a muted second line (name + phone, service
  + destination). The whole row target is obvious; the name is the link.
- Tabs or segmented controls show counts ("Overdue · 4"). Status uses `includes/status_badge.html`.
- On mobile, wide tables become stacked cards when the table would need sideways scrolling to be usable.
  Otherwise `.table-responsive`.

**Kanban board (CRM)**
- Column header: stage name, count, and (if cheap to calculate) total budget. Columns have a clear edge
  and equal width; the board scrolls sideways inside its own container, never the page.
- A card shows only what decides the next move: name, service icon + destination, travel date, owner
  avatar or "Unassigned", score chip, and an overdue follow-up marker. Everything else lives on the detail
  page.
- Drag affordance is visible on hover and focus; the drop target is obvious while dragging. The per-card
  "Move to stage" form is the keyboard and no-JS path, so keep it, but make it compact (e.g. behind a
  small "Move" control) instead of a full form on every card.
- On mobile, show one stage at a time with a stage switcher (with counts) instead of a squeezed
  multi-column board.

**Detail pages**
- Header: lead name, stage badge, score, owner, then actions on the right.
- Related records (follow-ups, conversation, stage and owner history) are compact timelines or
  mini-tables, not sentences joined by "·".
- **CRM**: the conversation from the inbox is readable as a chat (who said what, when), the next pending
  follow-up is pinned above the list, and history reads as events ("Moved from New to Quoted by Rahim,
  2 hours ago").

**Forms**
- Labels above inputs, help text below, errors inline in danger colour with a fix. Group fields in
  sections with headings. Inputs sized to their content (a date is not full width on desktop). Sticky
  action bar on long forms on mobile.
- **CRM**: the new-lead form is fast to fill on a phone call: contact first, then requirement, optional
  fields clearly optional. Phone inputs use `type="tel"` and `inputmode`; dates use date inputs.

**Accessibility (non-negotiable)**
- Contrast ≥ 4.5:1 for text, ≥ 3:1 for icons and borders. Focus ring always visible. 44px tap targets on
  mobile. Every icon-only button has an `aria-label`. Keyboard order follows visual order. Works with
  JavaScript off (the board too: moving a lead must work without drag-and-drop).

## 4. Tells that make a UI look AI-generated or beginner-made. Remove every one

- Everything is a card, cards inside cards, every section the same white box with the same padding.
- Random emoji or decorative icons beside every heading; icons that don't add meaning.
- Gradients, glows, coloured shadows, glassmorphism, big rounded "hero" blocks in a back-office tool.
- Several orange buttons on one screen; every action as a full button in a row.
- Centred text in data views; centred everything.
- Generic copy: "Welcome back!", "Manage your leads with ease", "Nothing here.", "Oops!", exclamation
  marks, Title Case Labels, ALL CAPS typed in the template.
- Uneven spacing: 12px here, 20px there, 15px somewhere else. Misaligned left edges.
- Numbers in the body font, left-aligned, inconsistent date formats.
- Bold used for emphasis everywhere, so nothing stands out.
- Long bare `dt/dd` lists, text joined with "·" or "—" to fake structure.
- Status shown only by colour; random badge or chip colours not from the status tokens.
- Placeholder text used as the label.
- Filters as a long single row of inputs that wraps awkwardly.
- Tables with no empty state, no hover, no visible link, no alignment rules.
- Kanban cards stuffed with every field and a full form; columns of different widths; the whole page
  scrolling sideways.
- Avatars, initials and chips in colours chosen for decoration rather than meaning.
- Pixel-perfect at 1280px, broken at 360px.
- New hues, new fonts, new shadows "to make it pop".

## 5. Process

1. Audit (section 2) → my approval.
2. Do **one page first**: `lead_detail.html`, the page salespeople live in. Implement, screenshot at
   360 / 768 / 1280px, and put before/after side by side.
3. **Critique yourself as a demanding design lead.** Score the after-screenshots 1–5 on: hierarchy,
   alignment and spacing, typography and numbers, action clarity, states, mobile, brand fit. Anything
   under 4: fix it and screenshot again. Show me the scores and what you changed.
4. After I approve the first page, extract what it introduced into shared includes and classes, then apply
   the same system to the remaining pages in this order: lead_list → lead_board → followups → forms →
   settings. One page or one tight group per round, with screenshots.
5. Check the shared pieces last: if you touched `sales/includes/lead_panel.html` or the generic settings
   templates, screenshot the Sales and other settings pages that use them.

## 6. Engineering rules (must still hold)

- Don't change behaviour, URLs, permissions, form fields or business logic. Visual and markup changes only.
  If a better layout needs data the view doesn't provide (summary strip, tab counts, column totals), add it
  in the view or service with a test, and say so in the audit first. Watch query counts
  (`core/tests/test_query_counts.py`): the board and list must not gain an N+1.
- Keep the kanban JSON endpoints (`crm:lead-move`, `crm:lead-score`) and their request shape unchanged. JS
  changes stay in `static/js/modules/kanban.js` and go through `static/js/utils/api.js`.
- All strings stay wrapped in `{% translate %}`. Bangla text will be ~30% longer, so leave room.
- Phone numbers and other identity data are shown only where the current page already shows them.
- Never `|safe` on user input. Keep `{% csrf_token %}` on every POST form.
- Fix anything wrong you find in passing (e.g. a hard-coded URL instead of `{% url %}`) and list it.
- When done: `core/tests/test_frontend_rules.py` passes, `crm` tests pass, the responsive check is clean at
  360 / 768 / 1280px, no console errors, no horizontal page scroll.

## 7. What to hand back each round

- The audit or the change summary (files touched, components added or reused).
- Before/after screenshots at three widths.
- Self-critique scores and what you fixed after scoring.
- Open questions where a product decision is mine, not yours.
