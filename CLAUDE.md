# CLAUDE.md

## Project

**Musafir Travel OS**: the internal back-office system (ERP) for **Musafir Tours**, a travel agency in Bangladesh.
Staff use it to run the whole business in one place: leads and the WhatsApp/Messenger inbox, customer records,
invoicing with reissues and refunds, vendor dues, service operations, expenses and profit & loss, HR and payroll,
and investors and loans. Every screen is behind sign-in, with access limited by role and data level.

- **Services sold** (`core.constants.ServiceType`): air tickets, visas, tour packages, hotels, Hajj/Umrah,
  medical travel, study abroad.
- **Users**: Musafir staff only (owner, admins, sales, accounts, operations, HR). One company, no branches:
  there is no branch model, field or filter anywhere.
  Customers never sign in. They only see read-only invoices, receipts and refund notes through signed share
  links (`/s/i/…`, `/s/r/…`, `/s/n/…`), and investors have a read-only portal.
- **Locale**: time zone `Asia/Dhaka`, money in BDT (`৳1,50,000.00`, South-Asian grouping), English UI that is
  ready for a Bangla translation.
- **Requirements and design**: `prd and design/MUSAFIR TOURS-PRD-SRS.pdf` (what to build) and
  `prd and design/Musafir ERP Prototype.html` (how it looks). Check both before building a new feature.
- **Status**: Release 1 is built (README.md). Later modules (`hr`, `operations`, `reports`, `investments`) were
  added after it.

## Stack

Python 3.12 · Django 5.2 · Bootstrap 5.3 · Bootstrap Icons · vanilla JavaScript (ES modules) ·
SQLite (development and tests) / PostgreSQL 16 (production) · Celery + Redis (background and scheduled jobs) ·
Gunicorn behind Nginx in production.

- Server-rendered templates. No SPA, no npm, no build step, no jQuery.
- Bootstrap, icons and fonts are pinned and vendored in `static/vendor/`. No CDN links.
- Dependencies are pinned in `requirements.txt`. Don't add a library unless Django, Bootstrap or the standard
  library can't do the job, and say why when you do.

## Commands

Use the virtualenv: `.venv/bin/python`, not bare `python`.

```bash
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_release1 --demo     # roles, templates, categories + demo company; writes .env.demo
.venv/bin/python manage.py seed_demo --months 12   # manual only: a year of demo business; adds, never replaces
.venv/bin/python manage.py runserver
.venv/bin/python manage.py makemigrations && .venv/bin/python manage.py migrate
.venv/bin/pytest                                     # tests (pytest-django; not manage.py test)
.venv/bin/black . && .venv/bin/flake8 && .venv/bin/mypy .
PATH=.venv/bin:$PATH scripts/check_quality.sh        # every gate: black, flake8, mypy, migrations, tests + coverage
.venv/bin/python manage.py simulate_inbound whatsapp --from +8801711000001 --text "Umrah for 2"   # fake inbound message
scripts/preview_server.sh [port]                     # throwaway preview on :8010, own SQLite + demo data
```

- Sign in locally with an account from `.env.demo` (e.g. `owner@musafir.test`). The browser preview config is
  `musafir-dev` in `.claude/launch.json`.
- **Visual checks use `musafir-preview`** (`scripts/preview_server.sh`, port 8010): its own SQLite database in
  `.claude/state/preview/` with demo data, sign-ins in `.claude/state/preview/passwords.env`. It never touches
  the development database; `FRESH=1` rebuilds it (about 10 seconds), `MONTHS=6` adds more demo business.
- With `CELERY_TASK_ALWAYS_EAGER=true` background jobs run inline, so no Redis is needed locally. A real worker
  on macOS needs `celery -A core worker --pool=solo`.
- Run the tests on PostgreSQL too before changing queries, locking or migrations:
  `DATABASE_URL=postgres://… .venv/bin/pytest -o addopts="" --create-db`. Use a database created for the test
  run, never one that holds real data.

## Structure

```
manage.py
features.json  # release switches: which sidebar pages are live (see "Release switches")
core/          # Django project package (settings.py, env.py, urls.py, celery.py) + shared code:
               # base models, money, numbering, notifications, mixins, querysets, validators, template tags
users/         # staff accounts, roles, module permissions, data levels, sign-in
company/       # company profile, settings, message templates
audit/         # append-only audit trail (AuditedModel)
customers/     # customers, travellers, documents (passport/NID), consent, duplicates, opening balances
crm/           # leads, stages, assignment rules, follow-ups
messaging/     # WhatsApp/Messenger/SMS/email providers, webhooks, inbox, outbound messages, greetings
vendors/       # vendors, vendor payments and dues
sales/         # invoices, lines, instalments, payments, reissues, refunds, share links
finance/       # money accounts, expenses, profit & loss
hr/            # employees, attendance, leave, salary advances, targets, payroll and payslips
operations/    # service cases, checklists, flight segments, bookings, tasks, calendar
reports/       # report definitions and XLSX export
investments/   # investors, investments, profit distributions, loans
templates/     # base.html, includes/ (shared partials), <app>/
static/        # css/ (tokens, base, components, layout, pages/), js/ (main.js, modules/, utils/), img/, vendor/
media/         # every uploaded file (MEDIA_ROOT), git-ignored
docs/          # operations.md (jobs, backups, restore, channels), SEO.md
scripts/       # check_quality.sh, backup.sh
```

- One app per business domain, at the top level (no `apps/` folder). Each app keeps its own `models.py`,
  `views*.py`, `forms.py`, `urls.py`, `services.py`, `constants.py`, `seed.py` and `tests/`.
- Exactly one settings file, `core/settings.py`. No settings package, no per-environment settings modules.
- Shared code lives in `core/`. Don't copy logic between apps.
- Apps talk to each other through the other app's `services.py`. A view doesn't query another app's models
  directly.

## Business rules (core building blocks)

Reuse these. Don't write a second version of any of them.

- **Base models** (`core/models.py`): every model inherits `TimeStampedModel`, directly or through `UUIDModel`
  or `SoftDeleteModel`. Records customers can see or reference (invoices, payments, cases) use `UUIDModel`, so
  ids can't be guessed.
- **Soft delete**: business records are never hard-deleted. Use `soft_delete()` / `restore()`; `objects` hides
  deleted rows and `all_objects` still sees them.
- **Audit**: business models also inherit `audit.mixins.AuditedModel`, which records every create, change and
  delete. The audit table is append-only, enforced by a database trigger on SQLite and PostgreSQL. Never update
  or delete audit rows.
- **Money**: `DecimalField(max_digits=12, decimal_places=2)` and `Decimal`, never `float`. Convert and round
  once with `core.money.to_money()` (ROUND_HALF_UP). Show amounts with the `bdt` template filter or
  `core.money.format_bdt()`.
- **Document numbers**: invoices, receipts, refund notes, vendor payments, expenses and service cases get
  gapless numbers per type and year (`INV-2026-00031`) from `core.services.next_document_number()`
  (prefixes in `core.constants.DOC_PREFIX`). Never number documents any other way.
- **Choices**: statuses and fixed sets of values are `TextChoices` in `core/constants.py` or the app's
  `constants.py`. No magic strings.
- **Business errors**: a service that refuses an action raises `core.exceptions.DomainError(code, message)`.
  Views turn it into a form error, a message, or the JSON error body (`DomainErrorJSONMixin`).
- **Notifications**: staff alerts go through `core.services.notify()` / `notify_many()` with a
  `NotificationKind`. Scheduled jobs only notify staff; nothing reminds customers automatically except
  consenting birthday/anniversary greetings.
- **Lists** are paginated (`core.constants.PAGE_SIZE`).

## Release switches (`features.json`)

Pages go live module by module. `features.json` (project root) lists every sidebar group and item of
`MENU` (`core/templatetags/menu.py`) as `true`/`false`; `core/features.py` reads it. Keep it in step
with the menu: Claude updates it whenever pages are added or the user asks to switch one.

- A page that is off leaves the sidebar, and every URL under its `prefix` (plus its `also` prefixes:
  share links, print views, its own APIs) answers 404 for everyone (`FeatureSwitchMiddleware`). A
  group that is off turns off all its items. Only `true` turns a page on; a missing item is off.
- Its dashboard cards, quick actions and panels, the reports that read it (`ReportDef.pages`) and its
  scheduled jobs (`@when_on("<item key>")` under `@shared_task`) are skipped too.
- Links to it from other modules are not hidden for you. When you switch an item off, wrap them in
  `{% load features %}{% if "<item key>"|feature_on %}…{% endif %}` (a path also works:
  `some_url|feature_on`), keeping the plain text where a name reads better than nothing.
- A new sidebar item goes into `features.json` in the same change (`manage.py check` and
  `core/tests/test_features.py` fail until it does). A page URL outside its item's `prefix` goes
  into the item's `also`. A new scheduled job gets `@when_on`; a new report gets `pages`.
- `FEATURES_FILE` picks the file (default `features.json`; empty = every page on). Tests always run
  with every page on. The file is re-read when it changes, so no restart is needed.

## Access control and security

- **Every view states its access rule.** Class-based views use `ModulePermissionRequiredMixin` with
  `permission_required`. A missing permission answers **404**, not 403, so the page "doesn't exist" for that
  role. Function views use the equivalent decorators.
- **Every object lookup is scoped** to the user's data level (`DataLevel`: own, team, company) with
  `Model.objects.visible_to(user)` or `ScopedObjectMixin`. A row outside the scope is a 404.
- **Identity data** (passport, NID, dates of birth, phone numbers) is shown only to staff allowed to see it and
  never written to logs. `core.logging.RedactIdentityFilter` is a safety net, not permission to log it.
- **Secrets** come from the environment only, through `core/env.py`. Channel secrets (`WA_MAIN_*`, `FB_MAIN_*`)
  are read with `env.channel_secret()` and never stored in the database.
- **Forms**: Django `Form`/`ModelForm` with explicit `fields`, and `{% csrf_token %}` on every POST form. No raw
  SQL unless it is parameterised and there's a written reason.
- **Webhooks** verify the provider's signature before doing anything, store the event, and process it in a
  Celery task.
- Never use `|safe` on user input. Run `manage.py check --deploy` before a production release.

## Uploads (media folder)

Every uploaded file goes in `media/` (`MEDIA_ROOT`): customer documents, chat media, receipts, HR documents,
case documents, the company logo, and anything added later.

- Use a `FileField`/`ImageField` with `upload_to=UUIDUploadTo("<folder>")` from `core/validators.py`. It stores
  `<folder>/<yyyy>/<mm>/<uuid>.<ext>`, so file names never reveal content. Validate type and size with
  `FileTypeValidator` (it checks the file's real bytes, not just the extension).
- Use the default storage. Don't write files anywhere else (`static/`, `/tmp`, the project root).
- **`media/` is never served directly**, and templates never link to `MEDIA_URL`. Every file goes out through a
  view that checks permission and scope, then returns a `FileResponse` (see `customers/views.py`,
  `finance/views.py`, `messaging/views_inbox.py`). Nginx serves `/static/` only.
- `media/` is not committed. Files the code depends on belong in `static/`.

## Integrations and background jobs

- Every outside service (WhatsApp Cloud API, Messenger, SMS gateway, email) sits behind one abstract interface
  in `messaging/providers/base.py`, with one class per provider. They're called only from services or tasks,
  never from views or templates.
- Development uses the `console` providers (`MESSAGING_PROVIDER=console`, `SMS_PROVIDER=console`,
  `EMAIL_URL=consolemail://`).
- Slow work (sending messages, processing webhooks, downloading media, alerts) runs in Celery tasks
  (`<app>/tasks.py`). Tasks must be **idempotent**, because a task can run twice (`acks_late`); key events and
  messages by their provider id.
- Scheduled jobs and their times are listed in `docs/operations.md`. Keep that table current when you add or
  change one.

## .env

`.env.example` lists every variable and is the source of truth. Copy it to `.env`.

- `core/env.py` is the **only** place that reads environment variables; `core/settings.py` imports from it.
  Nothing else reads `os.environ`.
- `DEBUG` toggles debug. `DATABASE_URL` picks the database (`sqlite:///db.sqlite3` or `postgres://…`).
  `CACHE_URL`, `REDIS_URL`, `EMAIL_URL` and the provider variables work the same way.
- When you add a variable, add it to `.env.example` and `core/env.py` together.
- Commit `.env.example`, never `.env` or `.env.demo`.

## Python and Django

- Follow PEP 8. `black` (line length 100) formats and `flake8` lints. Keep both clean.
- Type hints on every function and method; `mypy` with django-stubs checks them. A docstring on every public
  function, class and method.
- Clear names, small functions, comments explain *why*. Use `logging`, not `print`.
- **Thin views**: a view parses the request, calls a model method or service, and renders or redirects.
  Validation goes in forms, single-model rules in model methods, multi-model work in `services.py`.
- Repeated querysets go in a custom `QuerySet`/`Manager` (most apps have one).
- Every model has `__str__` and `Meta.ordering`. Every model change gets a migration.
- Every user-facing string is wrapped in `{% translate %}` / `gettext` / `gettext_lazy`, so Bangla can be added
  later.

## Database design

Follow relational database best practice. The code must work on both SQLite and PostgreSQL, so no
PostgreSQL-only fields or lookups.

- **Normalise (3NF).** Each fact lives in one place. Don't store a value that can be looked up or worked out
  (invoice totals, balances, overdue flags are calculated). Store a copy only when it is a snapshot that must
  not change later, like the price on an invoice line, and say why in a comment.
- **Relations are foreign keys.** Link rows with `ForeignKey`, `OneToOneField` or `ManyToManyField`, never an
  ID or name kept in a plain field. Use an explicit `through` model when the link carries its own data.
- **Pick `on_delete` on purpose.** `CASCADE` for child rows that mean nothing without their parent (an
  invoice's lines). `PROTECT` for records that must outlive changes (invoices, payments, vendors, customers).
  `SET_NULL` (with `null=True`) for optional links. Give every relation a `related_name`.
- **Enforce rules in the database too**: `unique=True`, `UniqueConstraint` (with a `condition` when needed)
  and `CheckConstraint` in `Meta.constraints`, with clear `name`s.
- **Right types.** `DecimalField` for money, timezone-aware `DateTimeField` for times, `BooleanField` for
  flags, `TextChoices`/`IntegerChoices` for fixed sets, `PositiveIntegerField` for counts and positions. No
  comma-separated lists or JSON for data you need to filter or join on.
- **Nulls.** Text fields use `blank=True` with `""`, not `null=True`. Use `null=True` only where "unknown" is
  a real state.
- **Index what you query.** `db_index=True` or `Meta.indexes` for columns used in filters, ordering and
  lookups. Foreign keys are indexed already. Don't add indexes nobody uses.
- **Keep reads lean.** Use `select_related` / `prefetch_related`; `core/tests/test_query_counts.py` guards the
  busy pages.
- **Keep writes consistent.** Multi-step writes (invoice + payment + allocation, refunds, payroll) go inside
  `transaction.atomic()`. Use `select_for_update()` or `F()` where two requests could change the same row
  (payments, balances, sequences). Test locking on PostgreSQL: SQLite hides those bugs.
- **Migrations are part of the design.** Keep schema and data migrations separate, make data migrations
  reversible where possible, and never edit a migration that has already run in production.

## Templates, CSS and JS

- Every page extends `base.html`. Use `{% static %}` for assets and `{% url %}` for links.
- **Modular, no repeated code.** Before writing something new, check whether it already exists and reuse it.
  Shared markup is in `templates/includes/` (`page_header`, `card`, `table`, `modal`, `form_field(s)`,
  `form_errors`, `pagination`, `empty_state`, `status_badge`, `money`, `history_timeline`, `settings_list`,
  `settings_form`, …). Settings pages use the generic views in `core/views_generic.py`.
- Bootstrap components and utilities first, then our own classes.
- All colours, spacing, radii, fonts, font sizes, line heights, motion and layers are CSS variables
  (`--mf-*`) in the one `:root` block in `static/css/tokens.css`, which also overrides Bootstrap's
  `--bs-*`. No hex values anywhere else. The only other blocks there are the `@media (min-width: 576px)`
  one that switches sizes to desktop density and the `prefers-reduced-motion` one that zeroes durations.
- No inline `style=""`, no ID selectors in CSS, no `!important`.
- CSS is split by purpose under `static/css/`, linked from `base.html` in this order: `tokens.css`, `base.css`,
  `components.css`, `layout.css`, then a page file in `pages/` only when needed (`pages/invoice.css`).
- JS is native ES modules under `static/js/`: `main.js` (entry, `<script type="module">`), `modules/` (one
  feature per file) and `utils/` (`api.js`, `dom.js`). Modules export functions and import what they need.
- AJAX goes through `static/js/utils/api.js` (adds the CSRF token); no `fetch()` anywhere else. Show loading,
  empty and error states.
- **JavaScript is for enhancement only.** Forms and links work without it. No inline `<script>` code and no
  `onclick`-style handlers; pass data with `json_script` or `data-` attributes.
- Every interactive element is reachable by keyboard and has a label.
- `core/tests/test_frontend_rules.py` checks most of these rules automatically. Keep it passing; don't weaken it.

## Search engines (no public pages yet)

The whole app is private, so nothing may be indexed. `docs/SEO.md` describes how.

- Every response sends `X-Robots-Tag: noindex, nofollow` (`NoIndexMiddleware`), `base.html` has the robots
  meta tag, and `robots.txt` is `Disallow: /`. Share pages also send `Cache-Control: private, no-store`.
- No `sitemap.xml` or `llms.txt` while there are no public pages.
- If a public page (e.g. a package or marketing site) is ever added, create a `pages` app with `pages/seo.py`
  (metadata and JSON-LD helpers), a generated sitemap, `robots.txt` and `llms.txt`, keep every staff page and
  share link `noindex`, and update `docs/SEO.md` first.

## Brand guideline

Follow this section for every screen, print page, share page, email and message template. When a change
touches the look of anything, check it against this section before calling it done. If the brand itself
changes (new logo, new colour), update this section, `static/css/tokens.css` and the brand test
(`core/tests/test_frontend_rules.py::test_brand_tokens_match_guideline`) together, in one change.

Sources: the logo files below and `prd and design/Musafir ERP Prototype.html` (how the UI looks).

### Logo

| File | What it is | Use it on |
|---|---|---|
| `static/logo/musafir-logo-colour.jpg` | Full-colour master: globe + "M" emblem, plane, sun, palm, navy "MUSAFIR", orange "TOURS" (447×447, white background) | Source file only: the PNGs below are made from it. Don't link it from pages |
| `static/logo/musafir-logo.png` | The full-colour logo with the white background removed (284×300, transparent) | The main logo on light backgrounds: sign-in card, printed documents, share pages, marketing |
| `static/logo/musafir-logo-dark.png` | The same logo for dark backgrounds: only the navy parts (wordmark, ring, plane, TM, lines) drawn in off-white (284×300, transparent) | The full logo on dark surfaces and dark marketing artwork |
| `static/img/musafir-emblem-dark.png` | The dark-background emblem without the wordmark (192×192, transparent) | Small sizes on dark surfaces where the name is written beside it: sidebar, sign-in hero, investor portal |
| `static/img/favicon.png` | The emblem (navy version) at 64×64 | Browser tab only |

- Name: **Musafir Tours** (company), **Musafir Travel OS** (this system). Tagline: **Born to Travel**. Keep the
  "TM" mark on the full-colour logo.
- Never recolour, stretch, rotate, crop, outline, add shadows to, or put text over the logo. Scale it only
  with its aspect ratio (`width` and `height` set, `img-fluid` where it can shrink).
- Clear space around the logo is at least the height of the "M" in "MUSAFIR". Minimum width: 120px for the
  full-colour logo, 32px for the emblem. The emblem is the only allowed crop, and only with the name next
  to it.
- Light backgrounds use the navy version; dark backgrounds use the `-dark` version, placed straight on the
  dark surface (no white tile). The `-dark` files are the only allowed recolour. All PNGs are made from the
  colour master; an SVG from the designer would still be sharper.
- Logo `<img>` tags get `alt=""` when the company name is written next to them, otherwise `alt="Musafir Tours"`.
- Logos live in `static/` (`static/logo/`, `static/img/`), never in `media/`. The company logo uploaded in
  settings is a separate, per-company file served through its view.

### Logo palette (measured from the full-colour logo)

These are the colours **in the artwork**. Use them for logo work, marketing and print artwork that sits
outside the app. In the UI they appear only as the chart tokens below; everything else uses the tokens in
the next table.

| Name | Hex | Where it is in the logo |
|---|---|---|
| Musafir navy | `#11254D` | "MUSAFIR" wordmark, divider lines, globe outline |
| Tours orange | `#F16C0D` | "TOURS" wordmark |
| Emblem orange | `#F9880E` | "M" emblem (with amber `#F9AD10` and deep orange `#E15C18` in its gradient) |
| Sun gold | `#F5D21C` | Sun |
| Ocean blue | `#06559F` | Globe, swoosh |
| Sky blue | `#098DC5` | Globe, water |
| Aqua | `#24C5D7` | Globe highlights, water |

### UI colours (tokens)

All colours, spacing, radii and fonts are CSS variables in the one `:root` block of `static/css/tokens.css`,
which also overrides Bootstrap's `--bs-*`. No hex, `rgb()` or `hsl()` values anywhere else (CSS, templates,
JS, emails). The test pins the core values below, so changing one means changing this table too.

| Role | Hex | Token | Use |
|---|---|---|---|
| Accent: Musafir orange | `#F47B20` | `--mf-accent` | Primary buttons, active nav item, selected states, focus ring, key highlights |
| Accent hover | `#E06D15` | `--mf-accent-hover` | Hover/pressed state of accent buttons |
| Text on accent | `#17181C` | `--mf-on-accent` | Text and icons on an orange fill (ink, **never white**: white on orange is 2.7:1) |
| Orange text | `#C75A0B` | `--mf-accent-ink` | Links (also `--bs-link-color`) |
| Small orange text | `#9A4706` | `--mf-orange-ink` | Orange labels/badges at body size (6.4:1 on white) |
| Accent tints | `#FDF0E4` / `#F6CDA6` | `--mf-accent-soft` / `--mf-accent-line` | Selected rows, highlight panels, their borders |
| Accent glow | `rgba(244,123,32,0.22)` | `--mf-accent-glow` | Soft orange glows on the dark sign-in hero only (corners, cursor spotlight) |
| Ink | `#17181C` | `--mf-ink` | Body text, headings |
| Ink 2 | `#4A4D57` | `--mf-ink-2` | Secondary text, labels |
| Ink 3 | `#8A8E99` | `--mf-ink-3` | Hints, placeholders, meta only (3.3:1: not for content people must read) |
| Ink deep | `#0C0D10` | `--mf-ink-deep` | Sign-in hero background (darker than the sidebar) |
| Background | `#F6F4F0` | `--mf-bg` | Page background (warm off-white) |
| Surface | `#FFFFFF` | `--mf-surface` | Cards, tables, panels, modals |
| Surface alt / muted | `#FAF8F5` / `#F0EDE7` | `--mf-surface-alt` / `--mf-surface-muted` | Table heads, zebra rows, wells |
| Border | `#E5E1D9` / `#D8D3C9` | `--mf-border` / `--mf-border-strong` | Card and input borders |
| Sidebar | `#17181C` | `--mf-sidebar-bg` | Dark sidebar; its text uses `--mf-sidebar-*` white alphas |

Status colours are only for feedback (badges, alerts, validation), never decoration or branding. Each has a
`-soft` background and `-line` border: `--mf-success` `#1F7A5C` (paid, done), `--mf-danger` `#A8301F`
(overdue, errors, destructive actions), `--mf-info` `#2A5FA8` (neutral info, in progress), `--mf-warning`
`#6E5300` (due soon, needs attention). Use them through `includes/status_badge.html` where it fits.

- Orange is the only brand hue in the UI. Use it sparingly: one primary (orange) button per view or form;
  other actions are outline or ghost buttons, or `btn-soft` (muted fill) for a panel's actions.
  A panel's one key action (lead panel: Open lead) may use `btn-soft-primary` (orange tint, never filled).
- Don't add new hues. Need a shade? Use an existing token; if none fits, add a tint of an existing hue to
  `tokens.css` and this table in the same change. The logo palette (navy, blues, gold) is not used in the UI
  outside charts unless this section is changed first.
- **Charts** (Chart.js, `static/js/modules/crm-chart.js`) may use the logo palette through the chart tokens
  `--mf-chart-navy` `#11254D`, `--mf-chart-ocean` `#06559F`, `--mf-chart-sky` `#098DC5`, `--mf-chart-aqua`
  `#24C5D7`, `--mf-chart-gold` `#F5D21C` and `--mf-chart-amber` `#F9880E`, plus `--mf-accent`. Only inside
  a chart (bars, pie slices, legend swatches), never for text, buttons or panels. Won is always
  `--mf-accent`; lost is `--mf-chart-navy`. Pie slices take orange, ocean, aqua, navy, gold, sky in turn,
  biggest first; past six the smallest fold into one grey (`--mf-ink-3`) "N more" slice. Every chart writes
  its figures as text too, so no colour has to carry meaning alone.
- Text contrast is at least 4.5:1 (3:1 for text 18px+ or 14px bold, icons and borders). Check every new
  text/background pair.

### Typography

- **Instrument Sans** (`--mf-font`): all UI text and headings. **Geist Mono** (`--mf-font-mono`): money,
  numbers in tables, document numbers (INV-…, RCP-…), PNRs, passport numbers, dates in tables.
- Both are self-hosted variable fonts in `static/vendor/fonts/`, declared once in `base.css` and preloaded in
  `base.html`. No other fonts, no Google Fonts or CDN links. Bangla text falls back to the system font.
- Body text 14px from 576px up and 16px below it (`--bs-body-font-size`, mobile first in `tokens.css`); inputs
  follow `--mf-input-font-size`, controls `--mf-control-height*` (44px on mobile).
  Headings weight 700 with slight negative letter-spacing; body 400; labels 500.
- **Type ramp.** Every `font-size` is a step of the ramp, never a raw value: `--mf-text-2xs` 11px (eyebrows,
  tags), `xs` 12px (meta, badges), `sm` 13px (secondary text, dense tables, mono), `base` 14px, `md` 16px
  (h6, icons in controls), `lg` 18px (card titles, h5), `xl` 20px (top bar, section titles), `2xl` 24px
  (page titles, figures), `3xl` 28px (intro titles), `4xl` 36px (the one big amount on a document), and
  `--mf-text-display` for the sign-in hero only. Line heights use `--mf-leading-none|tight|snug|normal`.
  Need a size that isn't there? Use the nearest step; adding a step means changing this list, `tokens.css`
  and `test_frontend_rules.py::TYPE_RAMP` together.
- Sentence case in buttons, headings, labels and messages ("Add payment", not "ADD PAYMENT"). Uppercase is
  only for small eyebrow labels (stat labels, table group labels), done in CSS with `text-transform` and
  letter-spacing, never typed in capitals.
- Money is always shown with the `bdt` filter (`৳1,50,000.00`), right-aligned in tables, in Geist Mono.

### Shape, space and elevation

- Spacing comes from `--mf-space-1`…`7` (4px → 48px) or Bootstrap spacing utilities. Radii from
  `--mf-radius-*` (5–10px; pills for badges and chips). Control heights from `--mf-control-height*`.
- The UI is flat: cards have a border, not a shadow (`--mf-shadow: none`). Shadows only on things that float
  (dropdowns, popovers, modals: `--mf-shadow-pop`) and small raised controls (`--mf-shadow-seg`,
  `--mf-shadow-knob`).
- Focus is always visible: `--mf-focus` (orange ring). Never remove an outline without replacing it.
- Motion is short and quiet: transitions use `--mf-duration-fast` (150ms), `--mf-duration` (200ms) or
  `--mf-duration-slow` (400ms) with `--mf-ease`, only on colour, background, border, opacity and transform.
  The tokens drop to 0 under `prefers-reduced-motion`, so a transition that reads them needs no extra rule.
  No entrance animations in the app (the sign-in hero is the one exception).
- Layers: `z-index` uses `--mf-z-topbar`, `--mf-z-sticky` or `--mf-z-skip-link` (slotted between
  Bootstrap's own), never a raw number. `-1` inside a component is fine.

### Icons, imagery and layout

- Icons: Bootstrap Icons only (vendored), outline style, sized with the text. An icon-only button has a
  visible tooltip or an `aria-label`.
- No stock photos or illustrations in the app. Travel imagery belongs to marketing, not the back office.
  One exception: the sign-in page has a small decorative flight-route line drawing in the hero and a
  plane with a dashed trail in the form side's corner (inline SVG, token colours only, `aria-hidden`,
  still when `prefers-reduced-motion` is set). Don't add others.
- Layout: dark collapsible sidebar + top bar + content, as in the prototype. Pages use `includes/page_header`,
  cards and tables from `templates/includes/`.
- Error pages (`templates/404.html`, `403.html`, `500.html`) share `includes/error_card.html` and
  `pages/error.css`: logo, code, title, what to do next, no app shell. Signed-out visitors (e.g. an old
  share link) get no staff links. `500.html` doesn't extend `base.html`, because Django renders it with no
  context.

### Customer-facing documents (invoice, receipt, refund note, payslip, share pages)

- Header: the company logo (from settings, else `static/logo/musafir-logo.png`) top-left, company
  name, address, phone and email (from the company profile) on the right; document type and number in
  Geist Mono.
- Black/ink text on white, orange only for the document title rule and totals highlight, so they print well
  in greyscale. Use `pages/print.css`; check print preview.

### Voice

- Clear, short, polite English, ready for Bangla. Address staff directly ("Add a payment"). Name things the
  way the business does: invoice, receipt, refund note, PNR, Hajj, Umrah.
- Error messages say what went wrong and what to do next. No exclamation marks, no emoji in the UI.

## Mobile-first (required)

- Design for 360px first, then add `@media (min-width: …)` at Bootstrap breakpoints (576, 768, 992, 1200).
- Use the Bootstrap grid: stack on mobile, columns from `md` up.
- No horizontal page scrolling. Tables go in `.table-responsive`. Images are `img-fluid`.
- Tap targets at least 44px. Body text at least 16px on mobile.
- Print pages (invoice, receipt, refund note, payslip, reports) use `pages/print.css`; check them in print
  preview too.

## Tests

- Write the test first, see it fail, then implement. `pytest-django` with `factory_boy` factories
  (`<app>/tests/factories.py`); never hard-code database ids.
- Cover model methods, services, permission and scope checks, form validation, and at least one view test per
  URL (status, template, and that a user without access gets 404).
- Mock every outside service (`responses` for HTTP, `time-machine` for dates). Tests never call a real API.
- Coverage stays at 80% or more overall and **100% branch coverage on money code** (`sales/services.py`,
  `sales/amounts.py`, `sales/querysets.py`, `vendors/services.py`, `finance/services.py`,
  `finance/reports.py`). Keep new money, payroll and investment code fully covered too.

### Test sub-agents

- No hook runs them. After changing code, Claude runs `test-runner` (and `responsive-checker` when
  templates, CSS or JS changed) itself before calling the work done. There is no Stop hook: it blocked
  sessions for other sessions' changes in the same folder.
- **`test-runner`** (`.claude/agents/test-runner.md`) runs only the affected tests: one test file → that file;
  app code → that app's tests; an app's `services`/`models`/`querysets`/`constants`/test factories → also the
  apps that import it; `core`/`users`/`audit`/`pyproject.toml`/`requirements.txt` → full suite; money files →
  plus 100% branch coverage; migrations/models → plus `makemigrations --check`; templates/CSS/JS → front-end
  rule tests and view tests. Changed `.py` files also get black, flake8 and mypy.
- **`responsive-checker`** (`.claude/agents/responsive-checker.md`, module check, run automatically) opens
  pages only inside the modules being worked on (apps with a changed file): changed page templates, the
  pages of the same app that include a changed partial, and the pages there that load a changed
  `css/pages/` or `js/modules/` file (if only that file changed, the app with most pages using it). It
  checks them with Playwright at 360, 768 and 1280px (plus print preview for print pages). Pages of other
  modules and files every module shares (`base.html`, `includes/`, `tokens`/`base`/`components`/`layout`
  CSS, `main.js`, `utils/`) are listed as not checked.
- **`responsive-checker-full`** (`.claude/agents/responsive-checker-full.md`, Sonnet) runs **only when
  asked** ("run the full responsive check", "check all sales pages"): every page from
  `change_scope.py --all-pages [--app …]`, same checks. Use it after shared CSS/JS/layout changes.
- Both responsive checkers take screenshots only of failures the numbers don't explain
  (`.claude/state/responsive/`). Start the `musafir-dev` preview before calling either.
- `test-runner` and `responsive-checker` only report. After a clean run they call
  `change_scope.py --mark-verified tests|responsive`, which stores a fingerprint in `.claude/state/`
  (git-ignored), so the plan's `pending` shows that check as done until the files change again. Docs
  and Markdown changes trigger nothing.
- **`e2e-tester`** (`.claude/agents/e2e-tester.md`, Sonnet) runs **only when asked** ("run the e2e tests",
  "e2e test the invoice flow"). Through the Playwright MCP it signs in as demo staff and walks whole
  flows (smoke, access/404, customer, lead, invoice → payment → share link, refund, expense, vendor,
  operations, HR, inbox). It snapshots `db.sqlite3` first and restores it afterwards, uses
  only console providers, and saves screenshots to `.claude/state/e2e/`. Start the `musafir-dev` preview first.
- **`code-reviewer`** (`.claude/agents/code-reviewer.md`, Sonnet) reviews the uncommitted diff (or a named
  commit, branch or path) against this file and reports blockers, should-fix items and nits. It runs only
  when the user asks for it. It never edits code.
- **`code-explainer`** (`.claude/agents/code-explainer.md`, Sonnet) explains a file, symbol, URL, business
  flow or diff in plain language, tracing it from URL to view, service, model and template. It runs only
  when the user asks for it. It never edits code.
- See the scope by hand: `.venv/bin/python scripts/change_scope.py`. When you change the routing rules,
  update `core/tests/test_change_scope.py` too. `scripts/check_quality.sh` is still the full gate for
  "Done means".

## Done means

`scripts/check_quality.sh` passes (black, flake8, mypy, no missing migrations, tests with coverage), the UI is
checked at 360px, 768px and 1280px, and `.env.example` and `docs/` (`operations.md`, `SEO.md`) are updated when
what they describe changes.

## Working rules

- Match the style of the surrounding code. Make the smallest change that works.
- This file is the project's rulebook now. The old Spec Kit files (constitution, specs) were removed; comments
  that cite "Constitution", "FR-…" or "research R…" point to them (still in git history before `73db765`).
  Don't add new references to them.
- Don't borrow conventions from other GTech projects' skills (e.g. `momentum-veridian`); take them from this file.
- Ask before deleting data or doing anything hard to undo. Never touch a database you didn't create for the task.
- Don't commit unless asked. Commits are small with conventional prefixes (`feat:`, `fix:`, `test:`, `docs:`,
  `refactor:`).
