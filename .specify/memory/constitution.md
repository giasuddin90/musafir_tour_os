<!--
Sync Impact Report
==================
Version change: 1.0.0 → 1.1.0
Bump rationale: MINOR. Principle I now requires a single `config/settings.py` driven by
environment variables, replacing the split settings package. Governance no longer names an
external skill as a guidance source. No code exists yet, so nothing needs migrating.

Earlier history: (unversioned template) → 1.0.0 at first ratification.

Modified principles (template slot → new title):
  - [PRINCIPLE_1_NAME] → I. Django App-Per-Domain Architecture
  - [PRINCIPLE_2_NAME] → II. Fat Models & Services, Thin Views
  - [PRINCIPLE_3_NAME] → III. Server-Rendered UI: Bootstrap 5 + Vanilla JavaScript
  - [PRINCIPLE_4_NAME] → IV. Test-First Quality Gates (NON-NEGOTIABLE)
  - [PRINCIPLE_5_NAME] → V. Data Integrity & Money Safety
Added principles:
  - VI. Security by Default
  - VII. Simplicity & DRY
Added sections:
  - Technology Stack & Constraints (was [SECTION_2_NAME])
  - Development Workflow & Quality Gates (was [SECTION_3_NAME])
Removed sections: none

Sources: user input (Python/Django, Bootstrap, plain JavaScript, single settings file).

Dependent templates: not modified by this command (plan/spec/tasks templates read this file at
runtime). The plan template's "Constitution Check" gate MUST be evaluated against Principles I–VII.

Follow-up TODOs:
  - Product scope and domain apps are taken from "prd and design/MUSAFIR TOURS-PRD-SRS.pdf"
    during /speckit-specify; the app list in Principle I is illustrative only.
-->

# Musafir Travel OS Constitution

## Core Principles

### I. Django App-Per-Domain Architecture

- The project MUST be a single Django project with exactly one settings file,
  `config/settings.py`. Differences between development, test, and production MUST be handled
  through environment variables (for example `DEBUG`, `DATABASE_URL`, `ALLOWED_HOSTS`), not
  through extra settings modules.
- Each business domain (for example bookings, customers, packages, payments, notifications)
  MUST live in its own app under `apps/`. One app owns one domain and its models.
- Shared code (abstract base models, mixins, validators, constants, template tags, utilities)
  MUST live in `apps/core/`. Logic MUST NOT be copied between apps.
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
  `apps/core/constants.py` or the owning app's `constants.py`. Magic strings are forbidden.
- External integrations (payment gateways, SMS, email, WhatsApp, airline or hotel APIs) MUST sit
  behind one abstract interface with one class per provider. They MUST be called only from
  services, never from views or templates.
- Work slower than ~200 ms (emails, SMS, PDF generation, third-party calls) SHOULD run
  asynchronously (Celery) once a task queue is introduced. Until then it MUST stay isolated in a
  service function, so it can be moved to a queue later without touching views.

**Rationale**: Logic kept in models and services can be reused and unit-tested without HTTP.

### III. Server-Rendered UI: Bootstrap 5 + Vanilla JavaScript

- Pages MUST be rendered server-side with Django templates in a three-level hierarchy:
  `base.html` → `layouts/<layout>.html` → `<app>/<page>.html`.
- Repeated markup (cards, tables, modals, form fields, pagination, alerts) MUST be a partial in
  `templates/components/` and used via `{% include %}`.
- Styling MUST use Bootstrap 5.3 components and utility classes first. Custom CSS goes in
  `static/css/` and MUST stay minimal. Inline `style=""` attributes are forbidden except for
  values computed at runtime.
- JavaScript MUST be plain (vanilla) ES6+ modules in `static/js/`. No SPA framework (React, Vue,
  Angular) and no jQuery may be added without a constitution amendment. Inline `<script>` blocks
  MUST be limited to passing configuration (for example `json_script`) to modules.
- AJAX calls MUST use `fetch()` with the Django CSRF token and MUST show loading, empty, and
  error states.
- Every page MUST work on a 375 px mobile screen, and every interactive element MUST be keyboard
  accessible and labelled.
- All user-facing strings MUST be wrapped in `{% translate %}` / `gettext` so the app is ready for
  Bangla (`bn`) translation.
- Vendor assets (Bootstrap, Bootstrap Icons) MUST be pinned to exact versions and served from
  `static/vendor/`.

**Rationale**: A server-rendered Bootstrap UI with plain JavaScript is easy to learn, fast to
build, and needs no front-end build pipeline.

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
- Foreign keys, `status`, `slug`, `is_active`, and `created_at` MUST be indexed.
- Multi-step writes (for example booking + payment + invoice) MUST run inside
  `transaction.atomic()`.
- List views MUST avoid N+1 queries by using `select_related` / `prefetch_related` and MUST be
  paginated.
- Every model change MUST ship with a committed migration. Migrations MUST NOT be edited after
  they are merged.

**Rationale**: Travel bookings and payments are financial records. They must be accurate,
auditable, and recoverable.

### VI. Security by Default

- Secrets and environment-specific values MUST come from environment variables (`django-environ`).
  An up-to-date `.env.example` MUST be committed, and `.env` MUST never be committed.
- Every view MUST state its access rule: `LoginRequiredMixin` plus role or permission mixins for
  class-based views, or the equivalent decorators. Every object lookup MUST be scoped to what the
  user is allowed to see.
- All forms MUST use Django `Form`/`ModelForm` validation and CSRF protection. Raw SQL is
  forbidden unless it uses parameters and is justified in the plan.
- Uploaded files MUST be validated for type and size and stored outside the code tree
  (`MEDIA_ROOT`, or object storage in production).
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

## Technology Stack & Constraints

| Layer        | Choice                                                                     |
|--------------|----------------------------------------------------------------------------|
| Language     | Python 3.12+                                                               |
| Framework    | Django 5.x (Django REST Framework only if a spec requires a JSON API, under `/api/v1/`) |
| Database     | PostgreSQL 16 (SQLite allowed only for local quick-start)                  |
| Frontend     | Django templates + Bootstrap 5.3 + Bootstrap Icons + vanilla ES6 JavaScript |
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
2. **Constitution Check**: `/speckit-plan` MUST confirm compliance with Principles I–VII before
   research and again after design. Any violation MUST be recorded in Complexity Tracking with a
   justification, or the plan is rejected.
3. **Branching**: one feature branch per spec (`NNN-feature-name`). Commits MUST be small and use
   conventional prefixes (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`).
4. **Pre-merge gates**: `black --check`, `flake8`, `mypy`, `pytest --cov` (≥80%), and
   `python manage.py makemigrations --check` MUST all pass.
5. **Review**: every merge MUST be reviewed against this constitution: thin views, tests present,
   no secrets, migrations included, and mobile layout checked.
6. **Definition of Done**: all acceptance scenarios from the spec pass, tests are green, the
   templates render correctly at 375 px and at desktop width, and the docs and `.env.example`
   are updated.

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

**Version**: 1.1.0 | **Ratified**: 2026-11-23 | **Last Amended**: 2026-11-23
