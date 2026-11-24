<!--
Sync Impact Report
==================
Version change: 1.1.0 → 1.2.0
Bump rationale: MINOR. Two principles added and existing guidance materially expanded; no
principle removed. No code exists yet, so nothing needs migrating.
  - Principle I: fixed repository layout. The Django project package is `core/` (settings.py,
    env.py, urls.py, wsgi.py, asgi.py), apps sit at the top level instead of under `apps/`, and
    shared code moves from `apps/core/` to `core/`.
  - Principle III: rewritten with the house template/CSS/JS rules. Shared partials move from
    `templates/components/` to `templates/includes/`; the `layouts/` level is dropped (every page
    extends `base.html`); design tokens in `tokens.css`; fixed CSS file split; JS split into
    `main.js` + `modules/` + `utils/`; no inline styles at all (the old runtime-value exception
    is gone), no ID selectors, no `!important`; forms must work without JavaScript.
  - Principle V: narrowed to records and money; indexing, transactions, N+1 and migration rules
    moved into Principle VIII.
  - Principle VI: uploads live in `media/`, which is git-ignored.
  - Added Principle VIII. Relational Database Design (3NF, real relations, deliberate
    `on_delete`, database constraints, types, nulls, indexes, concurrency, migrations).
  - Added Principle IX. SEO & AEO for Public Pages.
  - Technology Stack: code MUST run on both SQLite and PostgreSQL.
  - Workflow: Constitution Check now covers Principles I–IX; Definition of Done adds `docs/SEO.md`.

Earlier history: (unversioned template) → 1.0.0 at first ratification; 1.0.0 → 1.1.0 single
`config/settings.py` driven by environment variables.

Sources: user input (repository layout; database design; templates, CSS and JS; SEO and AEO).

Dependent docs updated to v1.2.0 (2026-11-24):
  - specs/001-travel-business-os/plan.md: Constitution Check rows I–IX, Storage, Project Structure,
    Complexity Tracking (audit trigger on both engines; generic relations).
  - specs/001-travel-business-os/data-model.md: Principle VIII conventions; derived invoice/line
    totals, statuses and overdue flags (no longer stored); blank text instead of null; named
    constraints; `pnr`/`ticket_no` columns; `Interaction.documents` M2M.
  - specs/001-travel-business-os/research.md, quickstart.md, tasks.md, contracts/routes.md,
    contracts/services.md, contracts/providers.md, contracts/ajax.md: new paths, derived figures,
    noindex/robots rules, SQLite + PostgreSQL test runs.
  - .specify/templates/plan-template.md: generic example only (`apps/admin`), no change needed.

Follow-up TODOs:
  - App names in the Principle I layout and the course-site examples in Principle IX
    (`course_schema`, lessons, quizzes, `/courses/<slug>/`) are examples from the house
    standard; the real Musafir apps, public pages and schema helpers come from the spec/plan.
  - `docs/SEO.md` must be created with the first public page.
-->

# Musafir Travel OS Constitution

## Core Principles

### I. Django App-Per-Domain Architecture

- The repository MUST follow this layout:

  ```text
  manage.py
  core/              # settings.py, env.py, urls.py, wsgi.py, asgi.py (the Django project package)
  <app>/             # accounts, courses, orders, pages, manage_panel: models, views, forms, urls, tests
  templates/         # base.html, includes/ (shared partials), <app>/
  static/            # css/ (modular), js/ (modules), img/, vendor/
  media/             # every uploaded file (MEDIA_ROOT)
  .env  .env.example
  ```

- The project MUST be a single Django project whose package is `core/`, with exactly one
  settings file, `core/settings.py`. Environment variables MUST be read in one place,
  `core/env.py`, and imported by `core/settings.py`. Differences between development, test, and
  production MUST be handled through environment variables (for example `DEBUG`,
  `DATABASE_URL`, `ALLOWED_HOSTS`), not through extra settings modules.
- Each business domain (for example bookings, customers, packages, payments, notifications)
  MUST live in its own top-level app directory next to `manage.py` (no `apps/` wrapper). One app
  owns one domain and its models. Each app keeps its own `models.py`, `views.py`, `forms.py`,
  `urls.py`, `services.py`, and `tests/`. The app names in the layout above are examples; the
  real app list comes from the feature spec and plan.
- Shared code (abstract base models, mixins, validators, constants, template tags, utilities)
  MUST live in `core/`, which is also listed in `INSTALLED_APPS` for that purpose. Logic MUST
  NOT be copied between apps.
- Apps MUST talk to each other through the other app's `services.py` functions. A view MUST NOT
  import and query another app's models directly.

**Rationale**: Clear boundaries keep features independent, testable, and easy for any team
member to locate.

### II. Fat Models & Services, Thin Views

- Business rules MUST live in model methods (single-model behavior) or `services.py`
  (multi-model orchestration). Views MUST only parse the request, call a model method or service,
  and render or redirect.
- Repeated querysets MUST be defined once in a custom `QuerySet`/`Manager`.
- Status values and choices MUST be defined once as `models.TextChoices` in
  `core/constants.py` or the owning app's `constants.py`. Magic strings are forbidden.
- External integrations (payment gateways, SMS, email, WhatsApp, airline or hotel APIs) MUST sit
  behind one abstract interface with one class per provider. They MUST be called only from
  services, never from views or templates.
- Work slower than ~200 ms (emails, SMS, PDF generation, third-party calls) SHOULD run
  asynchronously (Celery) once a task queue is introduced. Until then it MUST stay isolated in a
  service function, so it can be moved to a queue later without touching views.

**Rationale**: Logic kept in models and services can be reused and unit-tested without HTTP.

### III. Server-Rendered UI: Bootstrap 5, Modular CSS, Vanilla JavaScript

- Pages MUST be rendered server-side with Django templates. Every page MUST extend
  `templates/base.html`; page templates live in `templates/<app>/`. Assets MUST be referenced with
  `{% static %}` and links with `{% url %}`.
- Modular, no repeated code. Before writing something new, check whether it already exists and
  reuse it. Repeated markup (cards, tables, modals, form fields, pagination, alerts) MUST be a
  partial in `templates/includes/` used via `{% include %}`; repeated Python MUST be a helper or
  mixin; repeated CSS MUST be one shared class.
- Styling MUST use Bootstrap 5.3 components and utility classes first, then our own classes.
  Inline `style=""`, ID selectors, and `!important` are forbidden.
- All colours, spacing, and radii MUST be CSS variables in one `:root` block in
  `static/css/tokens.css` (this is also where Bootstrap's `--bs-*` variables are overridden).
  Hard-coded hex values anywhere else are forbidden.
- CSS MUST be split by purpose under `static/css/`, one small file each, all linked from
  `base.html` in this order: `tokens.css` (`:root` variables), `base.css` (reset, typography),
  `components.css` (buttons, cards, forms), `layout.css` (navbar, footer, grid helpers), then one
  file per page or app only when needed (for example `pages/orders.css`).
- JavaScript MUST be native ES modules under `static/js/`: `main.js` (the entry point, loaded
  with `<script type="module">`), `modules/` (one feature per file, for example `modal.js`,
  `form-validate.js`) and `utils/` (shared helpers such as `api.js`, `dom.js`). Each module
  exports functions and imports what it needs. Snippets MUST NOT be copy-pasted between files.
  No SPA framework (React, Vue, Angular) and no jQuery may be added without a constitution
  amendment.
- JavaScript is for enhancement only: forms and links MUST work without it. Inline executable
  `<script>` blocks and inline event handlers (`onclick` and similar) are forbidden. Data blocks
  are allowed: `json_script` for passing configuration to modules, and the JSON-LD block from
  Principle IX.
- AJAX enhancements MUST use `fetch()` through `static/js/utils/api.js` with the Django CSRF
  token and MUST show loading, empty, and error states.
- Every page MUST work on a 375 px mobile screen, and every interactive element MUST be keyboard
  accessible and labelled.
- All user-facing strings MUST be wrapped in `{% translate %}` / `gettext` so the app is ready for
  Bangla (`bn`) translation.
- Vendor assets (Bootstrap, Bootstrap Icons) MUST be pinned to exact versions and served from
  `static/vendor/`. Images go in `static/img/`.

**Rationale**: A server-rendered Bootstrap UI with small, single-purpose CSS and JS files is easy
to learn, fast to build, needs no front-end build pipeline, and keeps every rule in one place.

### IV. Test-First Quality Gates (NON-NEGOTIABLE)

- For every task: write the test → see it fail → implement → see it pass → refactor.
- Tests MUST use `pytest-django` with `factory_boy` factories. Fixtures MUST NOT hard-code
  database IDs.
- Required coverage: model methods, service functions, permission checks, form validation, and
  at least one view test per URL (status code, template used, and access control).
- Overall coverage MUST stay at or above 80%. Money, booking, and payment code MUST be at 100%
  branch coverage.
- External services MUST be mocked in tests. A test MUST NOT call a real gateway or API.

**Rationale**: Tests are the safety net that lets features change without breaking bookings or
payments.

### V. Data Integrity & Money Safety

- Every model MUST inherit from `core.TimeStampedModel`, either directly or through
  `SoftDeleteModel`/`UUIDModel`.
- Business records (bookings, customers, invoices, payments, packages) MUST be soft-deleted,
  never hard-deleted.
- Externally visible records (bookings, invoices, payments) MUST use UUID primary keys, so their
  IDs cannot be guessed by counting.
- Money MUST use `DecimalField` (`max_digits=12, decimal_places=2`) and Python `Decimal`.
  `float` is forbidden for currency. BDT MUST display as `৳1,500`.
- List views MUST be paginated.

**Rationale**: Travel bookings and payments are financial records. They must be accurate,
auditable, and recoverable.

### VI. Security by Default

- Secrets and environment-specific values MUST come from environment variables, read in
  `core/env.py` (`django-environ`). An up-to-date `.env.example` MUST be committed, and `.env`
  MUST never be committed.
- Every view MUST state its access rule: `LoginRequiredMixin` plus role or permission mixins for
  class-based views, or the equivalent decorators. Every object lookup MUST be scoped to what the
  user is allowed to see.
- All forms MUST use Django `Form`/`ModelForm` validation and CSRF protection. Raw SQL is
  forbidden unless it uses parameters and is justified in the plan.
- Uploaded files MUST be validated for type and size and stored only under `media/`
  (`MEDIA_ROOT`, or object storage in production). `media/` MUST be git-ignored.
- Passport, national ID, and other personal identity data MUST be visible only to authorized staff
  and MUST NOT be written to logs.
- `python manage.py check --deploy` MUST pass before any production release.

**Rationale**: The system holds customers' travel and identity data and handles payments.

### VII. Simplicity & DRY

- Build only what the current spec requires (YAGNI). New dependencies, services, or
  infrastructure MUST be justified in the plan's Complexity Tracking table.
- Prefer Django built-ins (auth, admin, forms, messages, generic class-based views) over
  third-party packages or custom code.
- Python code MUST follow PEP 8 (formatted with `black`, linted with `flake8`). Every function
  and method MUST have type hints, and every public function MUST have a docstring.

**Rationale**: A small, conventional codebase is easier to learn, review, and maintain.

### VIII. Relational Database Design

Follow relational database best practice. The code MUST work on both SQLite and PostgreSQL.

- **Normalise (3NF).** Each fact lives in one place. A value that can be looked up through a
  relation or worked out from other columns MUST NOT be copied. A copy is allowed only when it is
  a snapshot that must not change later (for example the price on an order or booking), and the
  field MUST carry a comment saying why.
- **Relations are foreign keys.** Rows MUST be linked with `ForeignKey`, `OneToOneField`, or
  `ManyToManyField`, never an ID or name kept in a plain field. Use an explicit `through` model
  when the link carries its own data.
- **Pick `on_delete` on purpose.** `CASCADE` for child rows that mean nothing without their
  parent (a module's lessons, a booking's line items). `PROTECT` for records that must outlive
  changes (orders, bookings, invoices, payments). `SET_NULL` (with `null=True`) for optional
  links. Every relation MUST have a `related_name`.
- **Enforce rules in the database too**, not only in forms: `unique=True`, `UniqueConstraint`
  (with a `condition` when needed), and `CheckConstraint` in `Meta.constraints`, each with a
  clear `name`.
- **Right types.** `DecimalField` for money (Principle V), timezone-aware `DateTimeField` for
  times, `BooleanField` for flags, `TextChoices`/`IntegerChoices` for fixed sets of values,
  `PositiveIntegerField` for counts and positions. Comma-separated lists or JSON MUST NOT hold
  data you need to filter or join on.
- **Nulls.** Text fields use `blank=True` with `""`, not `null=True`, so "empty" has one meaning.
  Use `null=True` only where "unknown" is a real state.
- **Index what you query.** Add `db_index=True` or `Meta.indexes` for columns used in filters,
  ordering, and lookups. Foreign keys are indexed already. Do not add indexes nobody uses.
- **Keep reads lean.** List and detail views MUST avoid N+1 queries with `select_related` /
  `prefetch_related`.
- **Keep writes consistent.** Multi-step writes (for example booking + payment + invoice) MUST run
  inside `transaction.atomic()`. Use `select_for_update()` or `F()` expressions where two requests
  could change the same row (payments, balances, counters).
- **Migrations are part of the design.** Every model change MUST ship with a committed migration.
  Keep schema and data migrations separate, make data migrations reversible where possible, and
  never edit a migration after it is merged (and therefore never one that has run in production).

**Rationale**: A normalised schema with real relations and database-level constraints keeps data
correct even when application code has a bug, and runs the same on SQLite and PostgreSQL.

### IX. SEO & AEO for Public Pages

Every public page MUST work for search engines (SEO) and answer engines such as ChatGPT, Claude,
Perplexity, and Google AI Overviews (AEO). `docs/SEO.md` describes what exists and MUST be kept
current whenever anything in this principle changes.

- **Server-rendered content.** Text, headings, and links are in the HTML before any JavaScript
  runs. Public content MUST NOT be loaded with JavaScript.
- **Metadata through `pages/seo.py`.** Every view passes an `SEO` object, and `base.html` renders
  the title, meta description, canonical URL (from `SITE_BASE_URL`, never the request host), Open
  Graph, and Twitter tags. Each page gets a unique title (about 60 characters) and description
  (about 155). Meta tags MUST NOT be hand-written in templates.
- **Structured data (JSON-LD).** One `@graph` per page, built with the helpers in `pages/seo.py`
  (`organization`, `course_schema`, `faq_schema`, `article_schema`, `breadcrumb_list`). A new type
  is added there as a helper, not inline in a template. It MUST match the visible page, including
  price, currency, and FAQs.
- **Answer-first content.** Put a short, direct answer at the top of each section (1–2
  sentences), then the detail. Write headings as the questions people ask ("How much does the
  course cost?"). Use real lists, tables, and `<details>` FAQs, and state facts plainly: price in
  BDT, number of modules, what's free, and the refund terms.
- **Semantic HTML.** Exactly one `<h1>` per page, headings in order, landmarks (`<header>`,
  `<nav>`, `<main>`, `<article>`, `<footer>`), and descriptive link text (no "click here").
  Images have real `alt` text, a `width` and `height`, and `loading="lazy"` below the fold.
- **Clean URLs.** Lowercase slugs, readable and stable (`/courses/<slug>/`). If a public URL has
  to change, add a 301 redirect.
- **Internal links.** Every public page is linked from somewhere and no more than two clicks from
  home. Breadcrumbs come from the same data as the `BreadcrumbList`.
- **Discovery files stay generated.** `sitemap.xml` (`pages/sitemaps.py`), `robots.txt`, and
  `llms.txt` (`pages/views.py`) are built from the database. Add new public pages to the sitemap,
  and to `llms.txt` if they matter to answer engines. Their contents MUST NOT be hard-coded.
- **Private stays private.** Dashboards, lessons, quizzes, checkout, receipts, and `/manage/` use
  `seo.noindex(...)`, are blocked in `robots.txt`, and are left out of the sitemap. Media
  responses send `X-Robots-Tag: noindex`. `llms.txt` MUST never describe private content.
- **Fast pages.** No render-blocking scripts, preloaded self-hosted fonts, sized images, and
  `fetchpriority="high"` on the hero image. Public pages run only a handful of queries
  (Principle VIII).
- **Test it.** When a public page is added or changed, add a test for its title, canonical URL,
  JSON-LD types, and robots directive, and check that private pages stay out of the sitemap.

**Rationale**: Public pages are how customers find the business; they must be readable by people,
search engines, and answer engines alike, while private data stays out of every index.

## Technology Stack & Constraints

| Layer        | Choice                                                                     |
|--------------|----------------------------------------------------------------------------|
| Language     | Python 3.12+                                                               |
| Framework    | Django 5.x (Django REST Framework only if a spec requires a JSON API, under `/api/v1/`) |
| Database     | SQLite (development) and PostgreSQL 16 (production); code MUST work on both, so no PostgreSQL-only fields or lookups |
| Frontend     | Django templates + Bootstrap 5.3 + Bootstrap Icons + vanilla ES6 modules    |
| Async/Cache  | Redis 7 + Celery, added only when a spec needs background work             |
| Testing      | pytest, pytest-django, factory_boy, coverage                               |
| Code quality | black, flake8, mypy (django-stubs)                                         |
| Runtime      | Docker + docker-compose for development; Gunicorn behind Nginx in production |
| Locale       | `Asia/Dhaka` time zone, BDT currency, English first with Bangla i18n ready |

Dependencies MUST be pinned in `requirements/{base,development,production}.txt`. Any stack change
requires a constitution amendment.

## Development Workflow & Quality Gates

1. **Spec Kit flow**: every feature goes through `/speckit-specify` → `/speckit-clarify` →
   `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`. Code MUST NOT be written before an
   approved spec and plan exist.
2. **Constitution Check**: `/speckit-plan` MUST confirm compliance with Principles I–IX before
   research and again after design. Any violation MUST be recorded in Complexity Tracking with a
   justification, or the plan is rejected.
3. **Branching**: one feature branch per spec (`NNN-feature-name`). Commits MUST be small and use
   conventional prefixes (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`).
4. **Pre-merge gates**: `black --check`, `flake8`, `mypy`, `pytest --cov` (≥80%), and
   `python manage.py makemigrations --check` MUST all pass.
5. **Review**: every merge MUST be reviewed against this constitution: thin views, tests present,
   no secrets, migrations included, no repeated code, and mobile layout checked.
6. **Definition of Done**: all acceptance scenarios from the spec pass, tests are green, the
   templates render correctly at 375 px and at desktop width, and the docs (including
   `docs/SEO.md` when public pages change) and `.env.example` are updated.

## Governance

- This constitution overrides all other practices, guides, and personal preferences in this
  repository. Where a skill, template, or habit conflicts with it, the constitution wins.
- **Amendments** MUST be made through `/speckit-constitution`, stating the reason and the impact,
  and MUST be approved by the project lead before merging. Work already in progress MUST be
  brought into compliance or carry a documented exception.
- **Versioning** follows semantic versioning: MAJOR for removing or redefining a principle, MINOR
  for adding a principle or section or materially expanding guidance, PATCH for clarifications
  and wording.
- **Compliance review**: every plan (Constitution Check), every pull request review, and
  `/speckit-analyze` runs MUST verify adherence. Unjustified complexity is grounds for rejection.
- Day-to-day coding guidance lives in the agent guidance file (`CLAUDE.md`). Where it disagrees
  with this constitution, this constitution prevails.

**Version**: 1.2.0 | **Ratified**: 2026-11-23 | **Last Amended**: 2026-11-24
