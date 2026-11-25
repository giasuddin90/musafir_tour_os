---

description: "Task list for Musafir Travel Business OS — Release 1 (Stories 1–6)"
---

# Tasks: Musafir Travel Business Operating System — Release 1

**Input**: Design documents from `/specs/001-travel-business-os/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Included. Constitution Principle IV (Test-First, NON-NEGOTIABLE) requires a failing test before
every implementation task. Each phase's test tasks come first and MUST fail before its implementation starts.

**Scope**: Release 1 = the P1 stories US1–US6. P2/P3 stories (US7–US12) are out of scope for this task list
and get their own `/speckit-specify` → `/speckit-tasks` cycle later.

**Field citations**: model tasks cite fields as `data-model.md Entity.field`. The data model is the canonical
source for types, choices, nullability, constraints and validation; a task restates a rule only when it narrows
it, and says so ("narrows: …").

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (US1–US6)
- Paths follow plan.md and Constitution I: `core/` (project package + shared code), top-level `<app>/`, tests in `<app>/tests/`, `templates/` (`base.html`, `includes/`, `<app>/`), `static/` (`css/`, `js/`, `img/`, `vendor/`), `media/`
- Every model task includes the data-model.md conventions (Constitution VIII): inherit the right base (`TimeStampedModel` / `SoftDeleteModel` / `UUIDModel` per the UUID/SD/A marks), `on_delete` and `related_name` on each relation, the named `UniqueConstraint`/`CheckConstraint`s, the listed indexes only, `blank=True` text instead of `null=True`, *derived* values as queryset annotations/properties (never stored fields), a comment on every *snapshot* field, and a committed migration
- Custom permissions from research R3 are declared in the `Meta.permissions` of the model named in each task

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project skeleton, tooling and the page shell every story uses

- [X] T001 Create the layout from plan.md: `manage.py` and root `conftest.py`; the project package `core/` (also an installed app); top-level Django apps `users`, `company`, `audit`, `customers`, `crm`, `messaging`, `vendors`, `sales`, `finance`, each with `apps.py`, `models.py`, `constants.py`, `services.py`, `forms.py`, `urls.py`, `views.py`, `admin.py`, `migrations/`, `tests/__init__.py`; plus `templates/` (`includes/`, one folder per app), `static/` (`css/pages/`, `js/modules/`, `js/utils/`, `img/`, `vendor/`), `media/` (in .gitignore), `docs/`, `requirements/`, `locale/`
- [X] T002 Write pinned dependencies in requirements/base.txt (Django 5.2.x, django-environ, psycopg[binary] 3.x, celery 5.5.x, redis, phonenumbers, requests), requirements/development.txt (pytest, pytest-django, factory-boy, coverage, time-machine, responses, black, flake8, mypy, django-stubs) and requirements/production.txt (gunicorn), all with exact versions (research R1)
- [X] T003 Write core/env.py (the only place env vars are read, via django-environ) and core/settings.py as the only settings module importing from core/env.py (`DEBUG`, `SECRET_KEY`, `DATABASE_URL` defaulting to SQLite, `REDIS_URL`, `ALLOWED_HOSTS`, `EMAIL_*`, `SMS_PROVIDER`, `SITE_BASE_URL`, `MESSAGING_INBOUND_CHANNELS`), `MEDIA_ROOT = BASE_DIR / "media"`, `TIME_ZONE="Asia/Dhaka"`, `LANGUAGE_CODE="en"`, `USE_I18N=True`, `AUTH_USER_MODEL="users.User"`, no password-reset URLs, secure cookie/HSTS settings when `DEBUG=False`; commit .env.example listing every variable (research R4, R7, R20)
- [X] T004 [P] Write Dockerfile and docker-compose.yml with services `web` (Gunicorn), `worker`, `beat`, `db` (PostgreSQL 16), `redis` (7), `nginx`; docker/nginx.conf serves `/static/` only and never `media/` (research R5, R21)
- [X] T005 [P] Configure black, flake8 (setup.cfg), mypy with django-stubs, and pytest (`DJANGO_SETTINGS_MODULE=core.settings`, `--cov`, branch coverage) in pyproject.toml
- [X] T006 Write core/celery.py (Celery app, `task_always_eager` when testing, empty beat schedule filled by later tasks), core/urls.py, core/wsgi.py, core/asgi.py
- [X] T007 [P] Vendor Bootstrap 5.3.8 and Bootstrap Icons 1.13.1 into static/vendor/ with versioned folder names
- [X] T008 Create templates/base.html — the only base: links the CSS files in order (tokens, base, components, layout, then a `page_css` block), loads static/js/main.js as `<script type="module">`, renders `<meta name="robots" content="noindex">`, one `<main>` landmark, and a `shell` block (sidebar + topbar + notifications bell from templates/includes/) that auth, print and share pages override; all strings in `{% translate %}`, no inline styles or scripts
- [X] T009 [P] Create reusable partials in templates/includes/: sidebar.html, topbar.html, notifications_bell.html, card.html, table.html, modal.html, form_field.html, pagination.html, alert.html, empty_state.html, money.html, status_badge.html, history_timeline.html
- [X] T010 [P] Write static/css/tokens.css (one `:root` block with all colours, spacing, radii and the Bootstrap `--bs-*` overrides), base.css, components.css, layout.css and static/css/pages/print.css (classes only: no ID selectors, no `!important`, no hex outside tokens.css); and static/js/main.js (imports the modules named in `data-module` attributes), static/js/utils/api.js (`fetchJSON()` with the CSRF header, loading/empty/error state helpers) and static/js/utils/dom.js
- [X] T011 [P] Create the root conftest.py (db fixtures, frozen-time helper, console providers forced, `django_assert_max_num_queries` available); each app keeps its factories in `<app>/tests/factories.py`
- [X] T012 [P] Add `/healthz` (DB and Redis status, research R21) and `/robots.txt` (`Disallow: /`) views in core/views.py routed in core/urls.py, and core/middleware.py adding `X-Robots-Tag: noindex` to every response including file downloads (Constitution IX, contracts/routes.md Search engines); write docs/SEO.md stating that Release 1 has no public pages and how that is enforced

**Checkpoint**: `docker compose up` serves `/healthz`; `pytest` runs (no tests yet); black/flake8/mypy pass on the skeleton

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Base models, numbering, permissions and data scope, audit, money accounts, the customer and vendor core, and the messaging core that every story uses

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Tests for Foundational (write first, must fail)

- [X] T013 [P] Test base models (TimeStampedModel timestamps, SoftDeleteModel `objects` vs `all_objects` and restore, UUIDModel keys) in core/tests/test_base_models.py
- [X] T014 [P] Test gapless document numbers per doc type, branch and year (`{PREFIX}-{BRANCH_CODE}-{YEAR}-{00000}`), year rollover, and two concurrent transactions, in core/tests/test_sequences.py
- [X] T015 [P] Test the `bdt` filter (`৳1,50,000.00`, `bdt:0`) and Decimal `ROUND_HALF_UP` helpers in core/tests/test_money.py
- [X] T016 [P] Test the upload validator (PDF/JPEG/PNG by magic bytes, renamed executables refused, ≤ 10 MB, UUID storage names) in core/tests/test_validators.py
- [X] T017 [P] Test `visible_to(user)` for OWN, TEAM (multi-level reporting tree), BRANCH and COMPANY, that out-of-scope detail URLs return 404, and that `StaffProfile.reports_to` cycles are refused, in users/tests/test_scope.py
- [X] T018 [P] Test audit: field diffs with masked sensitive values, sign-in/sign-out/failed signals, explicit `record()`, and that the database trigger rejects UPDATE and DELETE on audit rows (on SQLite and on PostgreSQL), in audit/tests/test_audit.py
- [X] T019 [P] Test `get_settings()` caching, `render_template()` refusing unknown placeholders per key, and the WhatsApp-template-name `CheckConstraint` on `MessageTemplate`, in company/tests/test_services.py
- [X] T020 [P] Test money accounts: case-insensitive unique name, `money_account_for()` accepts only an active account allowed for the branch whose kind matches the payment method (CASH↔CASH, BANK_TRANSFER↔BANK, BKASH, NAGAD, CARD) and raises `ACCOUNT_METHOD_MISMATCH` otherwise, in finance/tests/test_money_accounts.py
- [X] T021 [P] Test customer matching (E.164 phone normalisation incl. `01…`, `+880…` and foreign numbers; email lower-case; passport/NID upper-case without spaces; `""` never matches; single match links; conflicting identifiers create a DuplicateFlag and never merge) in customers/tests/test_matching.py
- [X] T022 [P] Test outbound sending rules (no consent → SKIPPED_NO_CONSENT, inside the 24-hour window → free text, outside → template, no template → SMS fallback, retries ×5, failure logged to the timeline + MESSAGE_FAILED notification, `messaging_outboundmessage_once_per_occasion` blocks duplicate automated sends) with console providers in messaging/tests/test_send_rules.py
- [X] T023 [P] Test notifications are created once per unread `dedupe_key` and marked read through the `notifications` JSON endpoint in core/tests/test_notifications.py

### Implementation for Foundational

- [X] T024 Implement `TimeStampedModel`, `SoftDeleteModel`, `UUIDModel` (data-model.md Conventions) and `DocumentSequence` (data-model.md DocumentSequence.doc_type, DocumentSequence.branch, DocumentSequence.year, DocumentSequence.last_number) in core/models.py with migration (the `branch` FK is added once company exists — order the migrations accordingly)
- [X] T025 [P] Define shared `TextChoices` (ServiceType, PaymentMethod, DataLevel, Module) in core/constants.py and `DomainError` with a stable `code` in core/exceptions.py
- [X] T026 [P] Implement Decimal helpers in core/money.py and the `bdt` filter in core/templatetags/money.py (research R13)
- [X] T027 [P] Implement the shared upload validator (magic bytes for PDF/JPEG/PNG, size limit argument, UUID file names) in core/validators.py, used by customer documents, chat media and expense receipts
- [X] T028 Implement `CompanyProfile` (data-model.md CompanyProfile.name, CompanyProfile.logo, CompanyProfile.trade_licence_no, CompanyProfile.iata_code, CompanyProfile.atab_no, CompanyProfile.address, CompanyProfile.phone, CompanyProfile.email, CompanyProfile.website), `Branch` (data-model.md Branch.name, Branch.code, Branch.address, Branch.phone, Branch.email, Branch.working_hours, Branch.is_active), `CompanySettings` (data-model.md CompanySettings.vat_enabled, CompanySettings.vat_rate, CompanySettings.lead_response_minutes, CompanySettings.follow_up_reminder_minutes, CompanySettings.passport_warning_months, CompanySettings.vendor_due_alert_days) and `MessageTemplate` (data-model.md MessageTemplate.key, MessageTemplate.channel, MessageTemplate.subject, MessageTemplate.body, MessageTemplate.whatsapp_template_name, MessageTemplate.is_active) in company/models.py with migration
- [X] T029 Implement `get_settings()`, `get_profile()` and `render_template()` (placeholder validation per key) in company/services.py (contracts/services.md company.services)
- [X] T030 Implement custom `User` with email sign-in (data-model.md User.email, User.full_name, User.mobile, User.password, User.role, User.is_active; `Meta.permissions` `reset_password`), `Role` (data-model.md Role.name, Role.group, Role.discount_limit_percent, Role.is_system), `RoleModuleScope` (data-model.md RoleModuleScope.role, RoleModuleScope.module, RoleModuleScope.data_level) and `StaffProfile` (data-model.md StaffProfile.user, StaffProfile.branch, StaffProfile.reports_to, StaffProfile.designation) in users/models.py with migration
- [X] T031 Implement `visible_scope()` and `team_user_ids()` (per-request cache) in users/services.py, `ScopedQuerySet.visible_to(user)` in core/querysets.py, and `ModulePermissionRequiredMixin` + `ScopedObjectMixin` (404 outside scope) in core/mixins.py (research R3)
- [X] T032 Implement `next_document_number()` with `select_for_update` in core/services.py (contracts/services.md core.services)
- [X] T033 Implement `AuditEntry` (data-model.md AuditEntry.actor, AuditEntry.action, AuditEntry.content_type, AuditEntry.object_id, AuditEntry.object_repr, AuditEntry.changes, AuditEntry.ip_address, AuditEntry.user_agent, AuditEntry.created_at) in audit/models.py; a separate reversible migration installing the trigger that blocks UPDATE/DELETE, one static SQL version per engine chosen by `schema_editor.connection.vendor` (PostgreSQL function + trigger; SQLite `RAISE(ABORT)` triggers); the `AuditedModel` mixin in audit/mixins.py, `record()` in audit/services.py and auth signal handlers in audit/signals.py (research R6)
- [X] T034 Implement `Notification` (data-model.md Notification.user, Notification.kind, Notification.text, Notification.url, Notification.is_read, Notification.dedupe_key) in core/models.py with migration, `notify()` in core/services.py, and the `notifications` JSON endpoints in core/views_api.py with static/js/modules/notifications.js for the topbar bell (contracts/ajax.md Notifications)
- [X] T035 Implement `MoneyAccount` (data-model.md MoneyAccount.name, MoneyAccount.kind, MoneyAccount.branch, MoneyAccount.is_active) in finance/models.py with migration — no chart of accounts, journal or ledger app (research R18)
- [X] T036 Implement `money_account_for()` in finance/services.py and the money-account settings screens in finance/views_settings.py, finance/urls.py and templates/finance/settings/money_account_list.html, money_account_form.html (contracts/services.md finance.services, contracts/routes.md Accounts)
- [X] T037 Implement `Customer` (data-model.md Customer.customer_type, Customer.name, Customer.primary_phone, Customer.email, Customer.messenger_psid, Customer.whatsapp_id, Customer.address, Customer.city, Customer.country, Customer.date_of_birth, Customer.anniversary, Customer.corporate_contact_person, Customer.corporate_billing_email, Customer.owner, Customer.branch, Customer.merged_into, Customer.notes; `Meta.permissions` `view_identity_documents`, `merge_customer`), `Traveller` (data-model.md Traveller.customer, Traveller.full_name, Traveller.gender, Traveller.date_of_birth, Traveller.passport_number, Traveller.passport_issue_date, Traveller.passport_expiry_date, Traveller.nationality, Traveller.nid_number, Traveller.relation), `CustomerDocument` (data-model.md CustomerDocument.customer, CustomerDocument.traveller, CustomerDocument.doc_type, CustomerDocument.file, CustomerDocument.original_name, CustomerDocument.content_type, CustomerDocument.size_bytes, CustomerDocument.expiry_date, CustomerDocument.uploaded_by; file validated with core/validators.py, stored under `media/documents/`), `Consent` (data-model.md Consent.customer, Consent.channel, Consent.status, Consent.source, Consent.recorded_by), `DuplicateFlag` (data-model.md DuplicateFlag.customer_a, DuplicateFlag.customer_b, DuplicateFlag.matched_on, DuplicateFlag.status, DuplicateFlag.resolved_by, DuplicateFlag.resolved_at) and `CustomerOpeningBalance` (data-model.md CustomerOpeningBalance.customer, CustomerOpeningBalance.direction, CustomerOpeningBalance.amount, CustomerOpeningBalance.as_of_date, CustomerOpeningBalance.note, CustomerOpeningBalance.created_by) in customers/models.py with migration, and the normalisers in customers/normalise.py — `CustomerDocument` and `CustomerOpeningBalance` live here because messaging (T040) and sales payments (US4) reference them
- [X] T038 Implement `find_matches()`, `get_or_create_from_contact()`, `has_consent()` and `record_consent()` in customers/services.py (research R12, contracts/services.md customers.services)
- [X] T039 [P] Implement `Vendor` (data-model.md Vendor.name, Vendor.vendor_type, Vendor.contact_person, Vendor.phone, Vendor.email, Vendor.address, Vendor.default_payment_days, Vendor.notes, Vendor.is_active; `Meta.permissions` `settle_vendor_refund`) in vendors/models.py with migration, so sales lines can reference vendors
- [X] T040 Implement `ChannelAccount` (data-model.md ChannelAccount.channel, ChannelAccount.display_name, ChannelAccount.external_id, ChannelAccount.branch, ChannelAccount.env_prefix, ChannelAccount.is_active), `Conversation` (data-model.md Conversation.channel_account, Conversation.contact_external_id, Conversation.contact_name, Conversation.customer, Conversation.branch; `Meta.permissions` `view_unassigned_conversation`), `ConversationRead` (data-model.md ConversationRead.conversation, ConversationRead.user, ConversationRead.last_read_at), `Interaction` (data-model.md Interaction.customer, Interaction.conversation, Interaction.channel, Interaction.direction, Interaction.message_type, Interaction.author, Interaction.body, Interaction.documents, Interaction.provider_message_id, Interaction.delivery_status, Interaction.occurred_at, Interaction.edited_at, Interaction.deleted_by_customer_at — `Interaction.lead` is added in US2 by T066 once `crm.Lead` exists) and `OutboundMessage` (data-model.md OutboundMessage.customer, OutboundMessage.interaction, OutboundMessage.template, OutboundMessage.channel, OutboundMessage.rendered_body, OutboundMessage.context_object, OutboundMessage.status, OutboundMessage.attempts, OutboundMessage.last_error, OutboundMessage.sent_at, OutboundMessage.fallback_of, OutboundMessage.scheduled_for) in messaging/models.py with migration
- [X] T041 [P] Implement provider interfaces and dev providers in messaging/providers/base.py (`InboundChannel`, `OutboundChannel`, `SendResult`, `InboundMessage`), messaging/providers/console.py, messaging/providers/sms.py (`SmsProvider`, `ConsoleSmsProvider`, HTTP adapter selected by `SMS_PROVIDER`) and messaging/providers/email.py (contracts/providers.md, research R9)
- [X] T042 Implement `send_to_customer()`, `log_interaction()` and `timeline()` in messaging/services.py and the retried `send_outbound_message` task in messaging/tasks.py (contracts/providers.md Sending rules)
- [X] T043 [P] Implement the log filter that redacts passport/NID patterns in core/logging.py and wire it into `LOGGING` in core/settings.py (research R5)
- [X] T044 [P] Write factory_boy factories for every foundational model in core/tests/factories.py, users/tests/factories.py, company/tests/factories.py, customers/tests/factories.py, vendors/tests/factories.py, finance/tests/factories.py, messaging/tests/factories.py
- [X] T045 Write `seed_release1` in core/management/commands/seed_release1.py with one `seed()` function per app (`<app>/seed.py`) so later stories add their own data: the nine roles with module scopes and the permissions that exist so far (research R3; `view_unassigned_conversation` for Sales Manager and Customer Support), English message templates, and `--demo` data from quickstart.md Setup (branches DHK and CTG, one user per role, the three-executive sales team, vendors ABC Consolidator and Al-Safa Travels, the four money accounts, customer Rahman Family with two travellers; demo passwords written to `.env.demo`)

**Checkpoint**: Foundation ready — `pytest core users audit company finance customers vendors messaging` passes

---

## Phase 3: User Story 1 - Set up the company and control who sees what (Priority: P1) 🎯 MVP

**Goal**: The owner configures company, branches, staff, roles and VAT; staff sign in with email + password and see only what their role allows; the super admin resets passwords; every change is audited.

**Independent Test**: spec.md US1 independent test; quickstart.md scenarios 1.1–1.8.

### Tests for User Story 1 (write first, must fail)

- [X] T046 [P] [US1] Test sign-in by email + password, 10 failures in 15 minutes locks the email+IP for 15 minutes, no forgot-password route exists, own password change needs the current password, in users/tests/test_auth.py
- [X] T047 [P] [US1] Test super-admin password reset (only with `reset_password`, ends the user's other sessions, audit PASSWORD_RESET without the password; old password stops working) and deactivation blocked while the user owns open work (`can_deactivate()` reasons), in users/tests/test_admin_flows.py
- [X] T048 [P] [US1] Test settings views (company, preferences, branches, templates, users, roles) for permissions, CSRF, a VAT change not touching earlier data, and templates rendering in company/tests/test_views.py and users/tests/test_settings_views.py
- [X] T049 [P] [US1] Test the audit viewer filters and company-only access (US1-5: a phone edit shows who, when, old and new value), and that the sidebar menu shows only permitted modules (US1-1), in audit/tests/test_views.py and core/tests/test_menu.py

### Implementation for User Story 1

- [X] T050 [US1] Implement `reset_password()`, `register_failed_sign_in()`, `is_sign_in_locked()` and `can_deactivate()` in users/services.py (contracts/services.md users.services, research R4)
- [X] T051 [US1] Implement sign-in (with lockout), sign-out, `/me/` and `/me/password/` views, forms and URLs in users/views.py, users/forms.py, users/urls.py with templates/users/sign_in.html, me.html, password_change.html (auth pages override the `shell` block) (contracts/routes.md Auth)
- [X] T052 [US1] Implement the staff user list/create/edit/deactivate screens and `/settings/users/<id>/reset-password/` in users/views_settings.py with templates/users/settings/user_list.html, user_form.html, reset_password.html
- [X] T053 [US1] Implement the roles screen (module actions grid, data level per module, discount limit) in users/views_settings.py and templates/users/settings/role_list.html, role_form.html
- [X] T054 [P] [US1] Implement company profile, preferences (VAT on/off + rate, SLA and alert windows), branches with working hours, and message templates screens in company/views.py, company/forms.py, company/urls.py and templates/company/profile.html, preferences.html, branch_list.html, branch_form.html, template_list.html, template_form.html
- [X] T055 [P] [US1] Implement the audit trail viewer with filters by user, object, action and date in audit/views.py, audit/urls.py and templates/audit/audit_list.html
- [X] T056 [US1] Build the permission-driven sidebar menu in core/templatetags/menu.py and templates/includes/sidebar.html
- [X] T057 [P] [US1] Create the printable company header partial (logo, branch address or head-office address, trade licence, IATA/ATAB) in templates/includes/company_header.html (US1-6; used by every print layout)

**Checkpoint**: US1 is fully usable — quickstart.md 1.1–1.8 pass

---

## Phase 4: User Story 2 - Capture every lead and work it to a result (Priority: P1)

**Goal**: WhatsApp and Messenger messages become leads automatically and every chat is synced into a Conversations inbox where staff reply; staff add other leads by hand; leads move through the pipeline, are assigned and reassigned, scored by hand and followed up.

**Independent Test**: spec.md US2 independent test; quickstart.md scenarios 2.1–2.21 (2.19 "Save to documents" completes in US3).

### Tests for User Story 2 (write first, must fail)

- [X] T058 [P] [US2] Test lead stage rules (any open ⇄ open, LOST needs a reason, reopen needs `reopen_lead`, one open lead per customer + service, `first_response_at` set on first outbound or move past NEW, `crm_lead_owner_or_auto_source` allows a null owner only for WhatsApp/Messenger leads) in crm/tests/test_models.py
- [X] T059 [P] [US2] Test assignment rules (priority, service/branch match, round-robin rotation under lock, fixed user, LEAD_ASSIGNED notification, unassigned leads notify users with `view_unassigned_conversation`) and no-response reassignment (both people notified, working-hours pause, unassigned leads skipped) under frozen time in crm/tests/test_assignment.py
- [X] T060 [P] [US2] Test follow-up reminders before due and the overdue notification (overdue derived from `status` + `due_at`, sent once per follow-up) in crm/tests/test_followups.py
- [X] T061 [P] [US2] Test webhooks with recorded Meta payload fixtures: GET verify-token handshake, POST signature check (403, nothing stored), idempotent provider event ids, status callbacks, STOP keyword withdraws consent without a lead, ingest creates/links customer and lead and notifies the owner once per unread conversation, in messaging/tests/test_webhooks.py and messaging/tests/fixtures/meta/
- [X] T062 [P] [US2] Test conversation sync with recorded Meta fixtures: one conversation per (account, contact) shared by later leads; messages ordered by sender time even when delivered out of order; a re-delivered message stored once; media creates `MessageAttachment(PENDING)` and `download_message_media` stores it under `media/messages/`; over-16 MB media stored as a label; unsupported types stored with a label; Messenger echo stored as "Sent outside the system" and not duplicated when it echoes a dashboard reply; customer edit/delete keep the original body; WhatsApp statuses move forward only; Messenger delivery/read watermarks mark earlier outbound messages; a failed status stores the error and notifies the sender, in messaging/tests/test_conversations.py
- [X] T063 [P] [US2] Test `reply_in_conversation()` under frozen time: text/image/PDF inside the 24-hour window → QUEUED then SENT with provider id; free text after 24 h → `REPLY_WINDOW_CLOSED`; WhatsApp template outside the window allowed, Messenger template → `TEMPLATE_UNSUPPORTED`; STOP sender → `CONSENT_WITHDRAWN`; `EMPTY_REPLY`, `FILE_INVALID`; retryable errors retry ×5 then FAILED and `retry_reply()` re-queues (`NOT_FAILED` otherwise); a reply sets the lead's `first_response_at`; replying to an unassigned conversation takes it; `take_conversation()` race → `ALREADY_ASSIGNED`; internal notes never sent; staff edit/delete of a channel message refused, in messaging/tests/test_reply.py
- [X] T064 [P] [US2] Test the inbox views and JSON contracts `inbox-poll`, `conversation-poll`, `conversation-reply`, `conversation-retry`, `conversation-presence`, `conversation-take` (shapes and error codes from contracts/ajax.md): own/team/branch/company scope, unassigned only with `view_unassigned_conversation`, out-of-scope id → 404, filters and `?q=` search, unread per user and mark-read on open/poll, reassigning the lead moves the conversation to the new owner (US2-12), attachment download needs scope, no edit/delete routes exist, every action works as a plain form POST, in messaging/tests/test_inbox_views.py
- [X] T065 [P] [US2] Test lead views (list filters incl. score, board, quick entry, detail showing customer balance and a document-upload link — FR-023) and JSON contracts `lead-move`, `lead-score`, `customer-search`, `duplicate-check` (shapes and error codes from contracts/ajax.md) in crm/tests/test_views.py

### Implementation for User Story 2

- [X] T066 [US2] Implement `Lead` (data-model.md Lead.customer, Lead.contact_name, Lead.contact_phone, Lead.contact_email, Lead.source, Lead.referral_by, Lead.campaign_tag, Lead.service, Lead.destination, Lead.travel_date, Lead.travellers_count, Lead.budget, Lead.stage, Lead.score, Lead.score_source, Lead.owner, Lead.branch, Lead.assigned_at, Lead.first_response_at, Lead.loss_reason, Lead.loss_note, Lead.closed_at; `Meta.permissions` `assign_lead`, `reopen_lead`), `LeadStageChange` (data-model.md LeadStageChange.lead, LeadStageChange.from_stage, LeadStageChange.to_stage, LeadStageChange.changed_by, LeadStageChange.reason, LeadStageChange.previous_owner, LeadStageChange.new_owner), `LossReason` (data-model.md LossReason.name, LossReason.is_active, LossReason.sort_order), `AssignmentRule` (data-model.md AssignmentRule.name, AssignmentRule.priority, AssignmentRule.service, AssignmentRule.branch, AssignmentRule.strategy, AssignmentRule.pool, AssignmentRule.last_assigned_index, AssignmentRule.response_minutes, AssignmentRule.is_active) and `FollowUp` (data-model.md FollowUp.lead, FollowUp.customer, FollowUp.assigned_to, FollowUp.due_at, FollowUp.channel, FollowUp.note, FollowUp.status, FollowUp.reminded_at, FollowUp.completed_at, FollowUp.outcome) with `FollowUp.objects.overdue(now)` in crm/models.py, choices in crm/constants.py, migration; plus a messaging migration adding `Interaction.lead` (data-model.md Interaction.lead) that depends on crm's initial migration
- [X] T067 [P] [US2] Implement `InboundEvent` (data-model.md InboundEvent.channel_account, InboundEvent.kind, InboundEvent.provider_event_id, InboundEvent.raw_payload, InboundEvent.received_at, InboundEvent.processed_at, InboundEvent.status, InboundEvent.error) in messaging/models.py with migration
- [X] T068 [US2] Implement `MessageAttachment` (data-model.md MessageAttachment.interaction, MessageAttachment.kind, MessageAttachment.provider_media_id, MessageAttachment.file, MessageAttachment.original_name, MessageAttachment.mime_type, MessageAttachment.size_bytes, MessageAttachment.download_status, MessageAttachment.saved_document) in messaging/models.py with migration, and `ConversationQuerySet.with_inbox_fields(user)` (derived owner, last message and preview, last inbound, reply-window end, `window_open`, unread count — data-model.md Conversation derived values) and `visible_to(user)` incl. unassigned in messaging/querysets.py (research R25)
- [X] T069 [US2] Implement `create_manual_lead()`, `assign_lead()` (LEAD_ASSIGNED; unassigned leads notify pick-up users), `reassign_unanswered_leads()` (LEAD_REASSIGNED to both people), `move_stage()`, `on_invoice_confirmed()`, `send_follow_up_reminders()` and `notify_overdue_follow_ups()` in crm/services.py (contracts/services.md crm.services, research R10, R11)
- [X] T070 [US2] Implement `WhatsAppCloudChannel` and `MessengerChannel` (handshake, HMAC-SHA256 `X-Hub-Signature-256`, parse incl. echo/edit/delete and unsupported types, statuses incl. Messenger watermarks, `send_text`, `send_template`, `send_media`, `fetch_media`, `window_ends_at`; secrets from env via `env_prefix`) in messaging/providers/whatsapp_cloud.py and messaging/providers/messenger.py (contracts/webhooks.md, contracts/providers.md, research R8)
- [X] T071 [US2] Implement `get_or_create_conversation()`, `inbox()`, `conversation_messages()`, `mark_read()`, `unread_total()`, `reply_in_conversation()`, `retry_reply()`, `add_note()`, `apply_delivery_status()`, `apply_inbound_change()`, `set_presence()`/`presence()` (Django cache, 30 s) in messaging/services.py and `take_conversation()` in crm/services.py (contracts/services.md messaging.services, contracts/providers.md Reply rules)
- [X] T072 [US2] Implement CSRF-exempt webhook views and URLs in messaging/views_webhooks.py (acknowledge < 1 s, store `InboundEvent`, enqueue), the `process_inbound_event` task in messaging/tasks.py, and `ingest_inbound_message()` in crm/services.py — gets or creates the `Conversation`, appends the message, links or creates the customer and lead (owner null when no rule assigns one), and notifies the owner of the new message once per unread conversation (contracts/webhooks.md Processing rules, FR-019f)
- [X] T073 [US2] Implement the `process_status_event` and `download_message_media` (retry ×5) tasks and extend `send_outbound_message` for conversation replies (text, media, template; stores the provider id; FAILED + MESSAGE_FAILED notification on final failure) in messaging/tasks.py (research R2, R25)
- [X] T074 [US2] Register the CRM beat jobs (`reassign_unanswered_leads`, `send_follow_up_reminders`, `notify_overdue_follow_ups` every 5 minutes) in crm/tasks.py and core/celery.py
- [X] T075 [US2] Implement lead list (filters stage, score, source, service, owner, branch, overdue; `?q=`), board, quick manual entry with live duplicate check, detail (requirement, timeline, follow-ups, customer balance, upload-document link — FR-023), edit, assign, lose and reopen views in crm/views.py, crm/forms.py, crm/urls.py and templates/crm/lead_list.html, lead_board.html, lead_form.html, lead_detail.html (contracts/routes.md CRM)
- [X] T076 [US2] Implement `lead-move` and `lead-score` JSON views in crm/views_api.py and the Kanban module with native drag-and-drop plus a keyboard "Move to stage" menu in static/js/modules/kanban.js with static/css/pages/kanban.css, on top of a plain "Move to stage" form that works without JS (contracts/ajax.md CRM)
- [X] T077 [P] [US2] Implement `customer-search` and `duplicate-check` JSON views in customers/views_api.py and static/js/modules/search.js (contracts/ajax.md Customers)
- [X] T078 [US2] Implement the follow-up list (mine/team, overdue first), create and done views in crm/views.py and templates/crm/followups.html, followup_form.html
- [X] T079 [P] [US2] Implement settings screens for assignment rules, loss reasons and channel accounts (env prefix only, no secrets) in crm/views_settings.py, messaging/views_settings.py and templates/crm/settings/*.html, templates/messaging/settings/*.html
- [X] T080 [US2] Implement the Conversations inbox pages — list with filters and search; conversation page with history ("Load earlier" pages of 50), lead/customer summary (stage, score, owner, balance; never cost), reply form (text, file, template picker when the window is closed, window countdown), internal note form, take/assign, retry and attachment download — in messaging/views_inbox.py, messaging/forms.py, messaging/urls.py, templates/messaging/inbox.html, templates/messaging/conversation.html and the shared message partial templates/messaging/includes/message.html (contracts/routes.md Messaging)
- [X] T081 [US2] Implement the inbox JSON views in messaging/views_api.py and static/js/modules/inbox.js (15 s list/badge poll, 5 s conversation poll with `after`/`status_since` cursors, paused on a hidden tab, 60 s back-off on errors, optimistic reply with status ticks, "X is typing" from presence, loading/empty/error states) plus static/css/pages/inbox.css and the "Inbox" sidebar entry with unread badge in templates/includes/sidebar.html (contracts/ajax.md Conversations inbox)
- [X] T082 [P] [US2] Write the `simulate_inbound` management command used by quickstart 2.1 and 2.12–2.21 (`--text`, `--image <path>`, `--document <path>`, `--status sent|delivered|read|failed --message-id`, `--echo`, `--edit`, `--delete`, `--sent-at` for out-of-order and window tests; signs the payload like Meta) in messaging/management/commands/simulate_inbound.py
- [X] T083 [US2] Extend the seed in crm/seed.py and messaging/seed.py: loss reasons (data-model.md LossReason), `assign_lead`/`reopen_lead` and crm module permissions per role, and with `--demo` a round-robin Visa assignment rule over the sales team plus WhatsApp and Messenger channel accounts (`WA_MAIN`, `FB_MAIN`)

**Checkpoint**: US1 + US2 work — quickstart.md 2.1–2.18 and 2.20–2.21 pass

---

## Phase 5: User Story 3 - See a customer's full picture in seconds (Priority: P1)

**Goal**: One customer profile with details, travellers, documents, timeline, consent and opening balance; passport-expiry alerts and consent-aware birthday/anniversary greetings (no automatic customer reminders). Bookings and the ledger panel are completed by US4 (T126).

**Independent Test**: spec.md US3 independent test; quickstart.md scenarios 3.1 and 3.4–3.9 (3.2–3.3 need US4 invoices) and 2.19.

### Tests for User Story 3 (write first, must fail)

- [X] T084 [P] [US3] Test document upload and serving (PDF/JPEG/PNG ≤ 10 MB stored under `media/documents/` with UUID names, served only with `view_identity_documents` + scope, no audit entry for viewing, masked passport/NID for other roles — US3-5) in customers/tests/test_documents.py
- [X] T085 [P] [US3] Test `create_opening_balance()` (one per customer, amount > 0, both directions, audited) and that the profile shows it, in customers/tests/test_opening_balance.py
- [X] T086 [P] [US3] Test merge (moves leads, travellers, documents, interactions, conversations and opening balance; soft-deletes the duplicate with `merged_into`; audits MERGE) and duplicate-flag resolution (merge / not duplicate) in customers/tests/test_merge.py
- [X] T087 [P] [US3] Test passport-expiry alerts to the owner within `passport_warning_months` (once per document) and birthday/anniversary greetings with consent, template and 24-hour rules, once per occasion, under frozen time in customers/tests/test_alerts.py
- [X] T088 [P] [US3] Test the profile view (timeline in date order with channel and author — US3-4, consent panel, support-role restrictions), the reply-on-channel and log call/note view, and `customer-travellers` JSON in customers/tests/test_views.py
- [X] T089 [P] [US3] Test "Save to documents": an inbound PDF/image attachment becomes a `CustomerDocument` with the chosen type and traveller, linked by `saved_document`, saved only once (`ALREADY_SAVED`), needs `customers.add_customerdocument` + scope, and follows the vault's identity-document rules, in messaging/tests/test_save_attachment.py

### Implementation for User Story 3

- [X] T090 [US3] Implement `create_opening_balance()` (research R18), `add_document()`, `merge_customers()`, `customers_with_passport_expiring()` and `service_history()` (returns an empty list until T126 wires it to `sales.services.lines_for_customer`) in customers/services.py (contracts/services.md customers.services)
- [X] T091 [US3] Implement customer list/search (name, phone, email, exact passport), create (duplicate check + optional opening balance), 360° profile (details, travellers, documents, timeline, consent, opening balance), edit, travellers, document upload/view and consent views in customers/views.py, customers/forms.py, customers/urls.py and templates/customers/customer_list.html, customer_form.html, profile.html, traveller_form.html, document_upload.html (contracts/routes.md Customers)
- [X] T092 [P] [US3] Implement duplicate list, merge and not-duplicate views in customers/views_duplicates.py and templates/customers/duplicates.html
- [X] T093 [US3] Implement `reply()` (timeline shortcut that calls `reply_in_conversation()`) in messaging/services.py and the reply-on-original-channel / log call / note view `/customers/<uuid>/messages/` in messaging/views.py with the timeline partial templates/messaging/timeline.html (conversation messages, notes and calls in one date-ordered list, reusing templates/messaging/includes/message.html) and static/js/modules/timeline.js
- [X] T094 [US3] Implement `passport_expiry_alerts` in customers/tasks.py and `send_occasion_greetings` in messaging/tasks.py, registered as daily jobs in core/celery.py (research R2)
- [X] T095 [P] [US3] Implement the `customer-travellers` JSON view (with passport warning flag) in customers/views_api.py (contracts/ajax.md Customers)
- [X] T096 [US3] Implement `save_attachment_to_vault()` in messaging/services.py and the "Save to documents" form (POST `/inbox/<uuid>/attachments/<id>/save/`) in messaging/views_inbox.py and templates/messaging/includes/message.html (FR-019g)

**Checkpoint**: US1–US3 work — quickstart.md 3.1, 3.4–3.9 and 2.19 pass

---

## Phase 6: User Story 4 - Sell services on one simple invoice, including refunds and reissues (Priority: P1)

**Goal**: One invoice per booking with direct and vendor lines; save as draft / save and send / save and receive payment; automatic statuses; reissue, refund and cancellation on the line; payments, receipts, refund notes, customer credit; VAT when enabled; the repeat-service list. No quotations, POS or inventory.

**Independent Test**: spec.md US4 independent test; quickstart.md scenarios 4.1–4.18 and 3.2–3.3.

### Tests for User Story 4 (write first, must fail)

- [X] T097 [P] [US4] Test the derived figures — `Invoice.objects.with_totals()` and `invoice.totals` give the same subtotal, VAT, total, settled, balance, status (research R14 table: DRAFT, UNPAID, PARTIALLY_PAID, PAID, CANCELLED, REFUNDED) and `is_overdue`; `InvoiceLine.objects.with_amounts()` gives line totals, profit and the derived line status, including a rejected refund returning the line to its previous status — in sales/tests/test_invoice_status.py (runs on SQLite and PostgreSQL)
- [X] T098 [P] [US4] Test `confirm_invoice()` with the data-model.md worked example (total ৳83,000, ABC owed ৳72,000, profits ৳8,000 + ৳3,000), number assignment, VAT snapshot, lead → WON, "vendor cost missing" lines with a VENDOR_COST_MISSING notification, customer without phone/email refused for "Save and send", discount over the role limit needs `approve_discount`, and "Save and receive payment" in one transaction (US4-2), in sales/tests/test_confirm.py
- [X] T099 [P] [US4] Test payments: partial (US4-4), multi-invoice allocation, overpayment → customer credit, paying with customer credit, opening-balance allocation, receiving account checked by `money_account_for()`, duplicate reference warning, receipt numbers, in sales/tests/test_payments.py
- [X] T100 [P] [US4] Test `reissue_line()` (US4-6: total ৳89,500, balance ৳6,500, PARTIALLY_PAID, ABC owed ৳77,000, old and new details kept, repeated reissues, the instalment schedule gets the reissue charge as a new instalment) in sales/tests/test_reissue.py
- [X] T101 [P] [US4] Test refunds with the research R15 formulas: US4-7 (customer ৳70,000, vendor pending ৳65,000, profit ৳3,000), refund before full payment, direct service, several reissues then a refund, charge/vendor-amount limits, whole-invoice refund, approval rules (`approve_refund`, requester ≠ approver unless super admin, REFUND_AWAITING_APPROVAL notification), rejection restores status, payout vs kept as credit, in sales/tests/test_refund.py
- [X] T102 [P] [US4] Test `cancel_invoice()` (only with nothing settled, vendor cost reversal, vendor cancellation charge stays owed, confirmed invoices not editable or deletable, drafts deletable) in sales/tests/test_cancel.py
- [X] T103 [P] [US4] Test VAT on confirm, on reissue charges and reversal on refunds, and that toggling VAT never changes confirmed invoices (US4-9, FR-014a, FR-038a) in sales/tests/test_vat.py
- [X] T104 [P] [US4] Test sales views and JSON contracts (`service-search`, `vendor-search`, `invoice-price`, `reissue-preview`, `refund-preview`, `payment-duplicate-check`), cost/profit hidden without `view_cost_price` on page, print and share link (US1-4, US4-10), share link expiry and `Cache-Control: private, no-store`, and 404 for `/quotations/`, `/pos/`, `/inventory/`, in sales/tests/test_views.py
- [X] T105 [P] [US4] Test `customer_ledger()` rows and signs from research R18 (opening balance in both directions as the first row, invoice, reissue, refund, cancellation, payment, customer-credit payment = no row, payout), `customer_balance()` (US3-2: ৳50,000 invoice, ৳30,000 paid → ৳20,000) and `customer_credit()`; write the balance invariant helper (each customer's and vendor's balance = sum of its ledger rows) used after every money test, in sales/tests/test_customer_ledger.py and core/tests/invariants.py
- [X] T106 [P] [US4] Test `sales.services.repeat_candidates()` and `customers.services.due_for_repeat()` (FR-029: CONFIRMED line of the chosen type with travel date in the chosen month; refunded and cancelled lines excluded; latest line per customer; owner and consent shown; OWN/TEAM/BRANCH scope; fixed query count; SQLite and PostgreSQL) and the `/customers/repeat/` view (default month = same month last year; "Add follow-up" opens the follow-up form and sends nothing) in customers/tests/test_repeat.py

### Implementation for User Story 4

- [X] T107 [P] [US4] Implement `ServiceItem` (data-model.md ServiceItem.name, ServiceItem.service_type, ServiceItem.default_price, ServiceItem.default_vendor, ServiceItem.is_active, ServiceItem.sort_order) in sales/models.py with migration and the service list settings screens in sales/views_settings.py with templates/sales/settings/service_list.html, service_form.html
- [X] T108 [US4] Implement `Invoice` (data-model.md Invoice.number, Invoice.customer, Invoice.lead, Invoice.branch, Invoice.owner, Invoice.issue_date, Invoice.due_date, Invoice.state, Invoice.vat_applies, Invoice.vat_rate_snapshot, Invoice.cancelled_at, Invoice.cancelled_by, Invoice.cancel_reason, Invoice.confirmed_at, Invoice.confirmed_by, Invoice.share_token_issued_at, Invoice.notes; `Meta.permissions` `view_cost_price`, `approve_discount`, `cancel_invoice`), `InvoiceLine` (data-model.md InvoiceLine.invoice, InvoiceLine.position, InvoiceLine.service_item, InvoiceLine.service_type, InvoiceLine.description, InvoiceLine.pnr, InvoiceLine.ticket_no, InvoiceLine.details, InvoiceLine.travellers, InvoiceLine.travel_date, InvoiceLine.quantity, InvoiceLine.unit_price, InvoiceLine.discount, InvoiceLine.vat_amount, InvoiceLine.vendor, InvoiceLine.vendor_cost, InvoiceLine.vendor_reference, InvoiceLine.vendor_cost_due_date, InvoiceLine.vendor_cancellation_charge; `Meta.permissions` `reissue_invoiceline`; index `sales_line_type_travel_idx`) and `Instalment` (data-model.md Instalment.invoice, Instalment.due_date, Instalment.amount) in sales/models.py with migration and choices in sales/constants.py, with the `with_totals()` / `with_amounts()` querysets and `totals` properties for the derived values (data-model.md Invoice.subtotal, Invoice.discount_total, Invoice.reissue_total, Invoice.refund_reversal_total, Invoice.vat_amount, Invoice.total, Invoice.amount_settled, Invoice.balance_due, Invoice.status, Invoice.is_overdue; data-model.md InvoiceLine.line_total, InvoiceLine.current_total, InvoiceLine.current_vendor_cost, InvoiceLine.profit, InvoiceLine.status)
- [X] T109 [P] [US4] Implement `LineReissue` (data-model.md LineReissue.line, LineReissue.reissued_on, LineReissue.old_details, LineReissue.new_details, LineReissue.new_travel_date, LineReissue.vendor_cost, LineReissue.customer_charge, LineReissue.vat_amount, LineReissue.reason, LineReissue.created_by) and `LineRefund` (data-model.md LineRefund.line, LineRefund.status, LineRefund.reason, LineRefund.refund_charge, LineRefund.vendor_refund_amount, LineRefund.revenue_reversed, LineRefund.vat_reversed, LineRefund.paid_for_line, LineRefund.customer_refund_amount, LineRefund.customer_settlement, LineRefund.vendor_refund_status, LineRefund.vendor_refund_settled_on, LineRefund.vendor_refund_method, LineRefund.vendor_refund_account, LineRefund.vendor_refund_reference, LineRefund.requested_by, LineRefund.approved_by, LineRefund.approved_at, LineRefund.rejected_reason; `Meta.permissions` `request_refund`, `approve_refund`) in sales/models_changes.py, re-exported from sales/models.py, with migration
- [X] T110 [P] [US4] Implement `Payment` (data-model.md Payment.number, Payment.customer, Payment.amount, Payment.received_on, Payment.method, Payment.receiving_account, Payment.reference, Payment.received_by, Payment.branch, Payment.share_token_issued_at; unallocated amount derived), `PaymentAllocation` (data-model.md PaymentAllocation.payment, PaymentAllocation.invoice, PaymentAllocation.opening_balance, PaymentAllocation.amount) and `CustomerRefundPayout` (data-model.md CustomerRefundPayout.number, CustomerRefundPayout.refund, CustomerRefundPayout.customer, CustomerRefundPayout.amount, CustomerRefundPayout.paid_on, CustomerRefundPayout.method, CustomerRefundPayout.paying_account, CustomerRefundPayout.reference, CustomerRefundPayout.paid_by, CustomerRefundPayout.share_token_issued_at) in sales/models_payments.py, re-exported from sales/models.py, with migration
- [X] T111 [P] [US4] Implement one details form per service type validating data-model.md InvoiceLine.details and filling data-model.md InvoiceLine.pnr and InvoiceLine.ticket_no for air tickets (AIR_TICKET, VISA, HOTEL, TOUR/HAJJ_UMRAH, MEDICAL, STUDY, OTHER) in sales/line_details.py
- [X] T112 [US4] Implement `price_invoice()` (discount limit, VAT setting, no writes), `save_draft()`, `confirm_invoice()` (number, VAT snapshot, lead WON via `crm.services.on_invoice_confirmed`, VENDOR_COST_MISSING notification, optional payment and share in the same transaction) and `set_vendor_cost()` (audited) in sales/services.py (contracts/services.md sales.services, research R14)
- [X] T113 [US4] Implement `record_payment()` (receiving account checked with `finance.services.money_account_for()`, allocations under `select_for_update()`, excess to customer credit, receipt number), `customer_balance()`, `customer_credit()` and `customer_ledger()` in sales/services.py (research R18)
- [X] T114 [US4] Implement `reissue_line()` (VAT on the charge, travel date and PNR/ticket update, reissue charge added to the instalment schedule) in sales/services.py (research R16)
- [X] T115 [US4] Implement `request_refund()` (one line or every line of an invoice; REFUND_AWAITING_APPROVAL to approvers), `approve_refund()`, `reject_refund()` and `pay_out_customer_refund()` in sales/services.py (research R15)
- [X] T116 [US4] Implement `cancel_invoice()`, `notify_overdue_invoices()`, `lines_for_customer()` and `share_link()` in sales/services.py, and the nightly `notify_overdue_invoices` task in sales/tasks.py registered in core/celery.py
- [X] T117 [US4] Implement the single invoice screen (customer header, line formset with per-type details, travellers, vendor + cost only for `view_cost_price`, totals, due date, instalments, buttons draft/send/pay with inline payment panel), draft edit/delete and confirm views in sales/views.py, sales/forms.py, sales/urls.py and templates/sales/invoice_form.html (research R19, contracts/routes.md Sales)
- [X] T118 [US4] Implement `service-search`, `vendor-search` and `invoice-price` JSON views in sales/views_api.py and the invoice-screen module (service type-ahead, defaults, traveller picker, live totals, payment panel) in static/js/modules/invoice.js with static/css/pages/invoice.css (contracts/ajax.md Invoice screen)
- [X] T119 [US4] Implement the invoice list (status, overdue, service, owner, branch, date, "vendor cost missing" filters; search by number, customer, PNR, ticket no.) and the invoice detail page (line cards with status badges, history timeline, payments, actions) in sales/views.py, templates/sales/invoice_list.html and templates/sales/invoice_detail.html
- [X] T120 [US4] Implement reissue and refund modals with live previews (`reissue-preview`, `refund-preview` JSON views) and the whole-invoice refund form `/invoices/<uuid>/refund/` in sales/views.py, sales/views_api.py, templates/sales/modals/reissue.html, templates/sales/modals/refund.html, templates/sales/refund_invoice.html and static/js/modules/line-actions.js
- [X] T121 [US4] Implement the refunds list (awaiting approval, vendor refunds pending), approve, reject and customer pay-out views, plus general customer-credit pay-out `/customers/<uuid>/credit/pay-out/`, in sales/views_refunds.py and templates/sales/refunds/refund_list.html, payout_form.html
- [X] T122 [US4] Implement invoice cancellation (reason + vendor cancellation charge per line) and the vendor-cost fill-in/correction view `/invoices/<uuid>/lines/<line-id>/vendor-cost/` in sales/views.py with templates/sales/cancel.html and templates/sales/vendor_cost.html
- [X] T123 [US4] Implement payment create (allocations, customer credit, opening balance), list, detail and the `payment-duplicate-check` JSON view in sales/views_payments.py, sales/views_api.py and templates/sales/payments/payment_form.html, payment_list.html, payment_detail.html
- [X] T124 [US4] Implement print templates for invoice, receipt and refund note (one layout, company header partial, per-type detail rows, never vendor/cost/profit) in templates/sales/print/invoice.html, receipt.html, refund_note.html — each extends base.html, overrides the `shell` block and adds static/css/pages/print.css
- [X] T125 [US4] Implement the share action `/invoices/<uuid>/share/`, `share_document()` in messaging/services.py (signed link by WhatsApp/SMS/email; DOCUMENT_READY template outside the 24-hour window), and the signed share pages `/s/i/`, `/s/r/`, `/s/n/` (30-day `TimestampSigner`, `noindex`, `Cache-Control: private, no-store`) in sales/views_public.py with templates/sales/public/invoice.html, receipt.html, refund_note.html (research R8, R19)
- [X] T126 [US4] Wire sales into earlier stories: "Create invoice" buttons and bookings, ledger and customer-credit panels on templates/customers/profile.html and templates/crm/lead_detail.html; the `/customers/<uuid>/ledger/` page (paginated, running balance) in customers/views.py and templates/customers/ledger.html; `service_history()` reading `sales.services.lines_for_customer` in customers/services.py
- [X] T127 [US4] Implement `repeat_candidates()` in sales/services.py (latest line per customer via `Subquery` + `OuterRef`, no `DISTINCT ON`, `Invoice.objects.visible_to(user)` — research R24), `due_for_repeat()` in customers/services.py (`select_related` customer and owner, one `prefetch_related` for consent), and the repeat-service list view (service + month filters, default same month last year, "Add follow-up" per row) in customers/views.py with templates/customers/repeat.html (contracts/routes.md Customers)
- [X] T128 [US4] Extend the seed in sales/seed.py: sales permissions per role (research R3 defaults — Sales Executive: request refund and reissue; Sales Manager and Accounts Officer: approve refund; cost/profit to Management, Accounts and Vendor Manager) and with `--demo` the service list (air ticket, visa processing fee, hotel, Umrah package, tour package)

**Checkpoint**: US1–US4 work — quickstart.md 4.1–4.18 and 3.2–3.3 pass; balance invariants hold

---

## Phase 7: User Story 5 - Know what we owe every vendor (Priority: P1)

**Goal**: Vendor directory with opening balances, vendor ledger filled from sales, vendor payments, vendor refunds received or adjusted, dues list with alerts.

**Independent Test**: spec.md US5 independent test (balance ৳27,000); quickstart.md scenarios 5.1–5.9.

### Tests for User Story 5 (write first, must fail)

- [X] T129 [P] [US5] Test vendor ledger rows and signs (research R17 table), each row linked to its invoice line or payment, and the balance with the US5 independent-test numbers (opening ৳100,000 + ৳72,000 + ৳40,000 − ৳150,000 − pending ৳35,000 = ৳27,000) and both opening-balance directions, in vendors/tests/test_ledger.py
- [X] T130 [P] [US5] Test vendor payments (US5-2 ৳212,000 − ৳150,000 = ৳62,000; allocations ≤ unpaid cost; unallocated applied oldest-first for display; paying account checked by `money_account_for()`; duplicate reference warning across customer and vendor payments; `VPY-…` numbers) in vendors/tests/test_payments.py
- [X] T131 [P] [US5] Test vendor refund settlement RECEIVED (recorded against the chosen money account; ledger row + amount) and ADJUSTED (reduces balance owed) in vendors/tests/test_refund_settlement.py
- [X] T132 [P] [US5] Test dues list ordering (oldest due first, then pending refunds) and `alert_vendor_dues` within `vendor_due_alert_days` to vendor managers and accounts, once per line, under frozen time in vendors/tests/test_dues.py
- [X] T133 [P] [US5] Test vendor views: ledger and dues pages need `view_cost_price`, directory shows balance owed and pending refunds, create with opening balance, out-of-scope 404, in vendors/tests/test_views.py

### Implementation for User Story 5

- [X] T134 [P] [US5] Implement `VendorOpeningBalance` (data-model.md VendorOpeningBalance.vendor, VendorOpeningBalance.direction, VendorOpeningBalance.amount, VendorOpeningBalance.as_of_date, VendorOpeningBalance.note, VendorOpeningBalance.created_by), `VendorPayment` (data-model.md VendorPayment.number, VendorPayment.vendor, VendorPayment.amount, VendorPayment.paid_on, VendorPayment.method, VendorPayment.paying_account, VendorPayment.reference, VendorPayment.branch, VendorPayment.paid_by, VendorPayment.note) and `VendorPaymentAllocation` (data-model.md VendorPaymentAllocation.payment, VendorPaymentAllocation.invoice_line, VendorPaymentAllocation.amount) in vendors/models.py with migration
- [X] T135 [US5] Implement `create_vendor()`, `record_vendor_payment()`, `settle_vendor_refund()`, `vendor_balance()`, `vendor_ledger()`, `dues()` and `alert_vendor_dues()` in vendors/services.py (contracts/services.md vendors.services, research R17; accounts checked with `finance.services.money_account_for()`; line data read only through `sales.services`)
- [X] T136 [US5] Implement the vendor directory (balance owed + pending refunds; `?q=`, type filter), create/edit with opening balance, vendor page (balance, dues, pending refunds, paginated ledger with running balance), vendor payment, refund settlement and all-vendor dues views in vendors/views.py, vendors/forms.py, vendors/urls.py and templates/vendors/vendor_list.html, vendor_form.html, vendor_detail.html, payment_form.html, refund_settle.html, dues.html (contracts/routes.md Vendors)
- [X] T137 [US5] Register the daily `alert_vendor_dues` task in vendors/tasks.py and core/celery.py
- [X] T138 [US5] Extend the seed in vendors/seed.py: vendor payment and `settle_vendor_refund` permissions for Vendor Manager and Accounts Officer, and the VENDORS module scope per role

**Checkpoint**: US1–US5 work — quickstart.md Story 1–5 scenarios pass

---

## Phase 8: User Story 6 - Track expenses and see the profit (Priority: P1)

**Goal**: Simple accounting — record expenses (category, amount, paid-from money account, optional receipt and booking link), an expense report, and a profit & loss statement (sales − vendor costs − expenses) for any period and branch, with drill-down, print and CSV. No chart of accounts, journal, reconciliation, balance sheet, cash flow, fixed assets or period close.

**Independent Test**: spec.md US6 independent test (net profit ৳5,000); quickstart.md scenarios 6.1–6.16.

### Tests for User Story 6 (write first, must fail)

- [X] T139 [P] [US6] Test expenses: required fields, `finance_expense_amount_positive`, `spent_on` not in the future, `EXP-…` numbers per branch and year, inactive category or account refused, account allowed for the branch, linked line must be on a CONFIRMED invoice in the user's scope, soft delete and restore, audit entries for create/edit/delete/restore, in finance/tests/test_expenses.py
- [X] T140 [P] [US6] Test `possible_duplicate_expenses()` and the `expense-duplicate-check` JSON (same date, amount, category and payee, payee case-insensitive, deleted expenses ignored, warning never blocks saving) in finance/tests/test_duplicates.py
- [X] T141 [P] [US6] Test `expense_report()` with the Story 6 numbers (total ৳7,500; Office rent ৳6,000 = 80%, Internet & phone ৳1,500 = 20%), the change against the comparison range (previous calendar month for a whole month — 1–30 Nov vs 1–31 Oct, 1–31 Mar vs Feb incl. leap year — otherwise the same number of days before), 12-month `TruncMonth` totals, every filter and the data-level scope, in finance/tests/test_expense_report.py (runs on SQLite and PostgreSQL)
- [X] T142 [P] [US6] Test `profit_and_loss()` with the Story 6 independent test (sales ৳89,500, vendor costs ৳77,000, gross profit ৳12,500, expenses ৳7,500, net profit ৳5,000), the US4-7 refund (sales +৳10,000, vendor costs +৳7,000), a cancelled invoice (only its cancellation charge, on the cancellation date), a refund and a reissue in a later month, VAT excluded and shown as a note, the vendor-cost-missing warning, a negative result labelled "Net loss" with a positive amount on screen and the signed figure in the CSV (quickstart 6.15), the comparison column via `comparison_range()` incl. a custom 10–19 range compared with the 10 days before it (quickstart 6.16), a refund on a part-paid line reducing sales by line total − refund charge, and branch statements adding up to the all-branches one, in finance/tests/test_profit_loss.py
- [X] T143 [P] [US6] Test `sales_figures()` against the research R23 source table, `sales_figure_rows()` (drill-down rows add up to each figure) and `line_for_expense()` (scope, CONFIRMED only, `LINE_NOT_LINKABLE`) in sales/tests/test_sales_figures.py
- [X] T144 [P] [US6] Test line profit minus linked expenses (US6-4: visa line ৳3,000 → ৳2,500 after a ৳500 courier expense; the P&L counts it once, under Expenses) in sales/tests/test_line_profit_expenses.py
- [X] T145 [P] [US6] Test finance views: `view_profit_loss` and expense permissions, a Sales Executive sees no Accounts menu and gets 404 (US6-9), data-level scope, receipt upload validation and private serving (`Cache-Control: no-store`), CSV (UTF-8 BOM, filters in the first rows) and print views, `invoice-line-search` JSON, the expense form without JS, and 404 for `/accounts/journals/` and `/accounts/chart/`, in finance/tests/test_views.py

### Implementation for User Story 6

- [X] T146 [P] [US6] Implement `ExpenseCategory` (data-model.md ExpenseCategory.name, ExpenseCategory.is_active, ExpenseCategory.sort_order) and `Expense` (data-model.md Expense.number, Expense.spent_on, Expense.category, Expense.amount, Expense.paid_from, Expense.payee, Expense.note, Expense.receipt, Expense.invoice_line, Expense.branch, Expense.owner; `Meta.permissions` `view_profit_loss`; receipts validated with core/validators.py and stored under `media/receipts/`) with the named constraints and the two indexes in finance/models.py with migration
- [X] T147 [US6] Implement `sales_figures()`, `sales_figure_rows()` and `line_for_expense()` in sales/services.py (research R23 source table; contracts/services.md sales.services)
- [X] T148 [US6] Implement `record_expense()`, `possible_duplicate_expenses()`, `update_expense()`, `delete_expense()`, `restore_expense()` and `linked_expense_total()` in finance/services.py, and subtract `linked_expense_total()` in the `InvoiceLine.objects.with_amounts()` profit annotation in sales/models.py (FR-059)
- [X] T149 [US6] Implement `comparison_range()`, `expense_report()`, `profit_and_loss()` (Net profit / Net loss label), `profit_and_loss_rows()` and `to_csv()` (signed figures, UTF-8 BOM, filters first) in finance/reports.py, exposed through finance/services.py (research R23)
- [X] T150 [US6] Implement expense list (filters, search, filtered total, deleted filter), new ("Save and add another"), detail, edit, delete, restore and receipt views in finance/views.py, finance/forms.py, finance/urls.py with templates/finance/expense_list.html, expense_form.html, expense_detail.html (contracts/routes.md Accounts)
- [X] T151 [US6] Implement `expense-duplicate-check` and `invoice-line-search` JSON views in finance/views_api.py and static/js/modules/expense.js (duplicate warning, invoice-line picker) on top of a plain form that works without JS (contracts/ajax.md Accounts)
- [X] T152 [US6] Implement the expense report and profit & loss pages (period and branch filters, comparison column, vendor-cost-missing warning with a link to those lines, drill-down page, CSV download) in finance/views_reports.py with templates/finance/expense_report.html, profit_loss.html, profit_loss_rows.html and print layouts templates/finance/print/expense_report.html, profit_loss.html (extend base.html, override `shell`, add static/css/pages/print.css and the company header partial)
- [X] T153 [P] [US6] Implement the expense-category settings screens (deactivate only once used) in finance/views_settings.py with templates/finance/settings/category_list.html, category_form.html, and add the Accounts menu (Expenses, Expense report, Profit & loss) to core/templatetags/menu.py
- [X] T154 [US6] Extend the seed in finance/seed.py: the expense categories from spec FR-055a, the FINANCE module scope, expense permissions for Accounts Officer and Management/Owner, and `view_profit_loss` for those two roles only (FR-059a)
- [X] T155 [US6] Show linked expenses on the invoice line card (roles with `view_cost_price` only) and an "Add expense for this line" link to `/accounts/expenses/new/?line=<id>` in templates/sales/invoice_detail.html

**Checkpoint**: Release 1 complete — all quickstart.md Story 1–6 scenarios pass

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Quality gates and checks that span all six stories

- [X] T156 [P] Add query-count tests (`django_assert_max_num_queries`) for lead list, inbox list, one conversation page, `inbox-poll`, `conversation-poll`, customer profile, invoice list/detail, vendor page, expense list, expense report and profit & loss, fixing any N+1 with `select_related`/`prefetch_related`, in core/tests/test_query_counts.py
- [X] T157 [P] Add a one-year performance test for `profit_and_loss()` and `expense_report()` with ~36,000 invoice lines and ~6,000 expenses (each under 10 s, SC-007) in finance/tests/test_performance.py
- [X] T158 [P] Check every Release-1 template at 375 px, keyboard-only (labels, focus order, modal focus trap) and with JavaScript off, and grep templates/ and static/ for inline `style="`, inline scripts or `on*=` handlers, ID selectors, `!important` and hex colours outside tokens.css; fix every hit (quickstart X.2, X.8, X.9)
- [X] T159 [P] Add a log-scan test that runs the demo flows and asserts no passport/NID numbers appear in logs, in core/tests/test_log_redaction.py (quickstart X.4)
- [X] T160 [P] Write the backup script (daily `pg_dump` + `media/` archive, 30-day retention) and restore notes in scripts/backup.sh and docs/operations.md (research R21, SC-008)
- [X] T161 Run `python manage.py check --deploy` with production env values and fix every warning in core/settings.py (quickstart X.3)
- [X] T162 Enforce coverage gates (≥ 80% overall; 100% branch for `sales`, `vendors`, `finance`) in pyproject.toml and confirm `black --check`, `flake8`, `mypy`, `makemigrations --check` pass and the full suite passes on both SQLite and PostgreSQL (quickstart Quality gates)
- [X] T163 [P] Write README.md (setup, seed, run, test), bring docs/SEO.md up to date, and update .env.example with every variable added during implementation
- [X] T164 Run every scenario in specs/001-travel-business-os/quickstart.md (incl. X.1–X.10) end to end on the docker-compose stack and record the results in specs/001-travel-business-os/checklists/quickstart-run.md

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies
- **Foundational (Phase 2)**: depends on Setup — BLOCKS all user stories
- **US1 (Phase 3)**: depends on Foundational only
- **US2 (Phase 4)**: depends on Foundational; uses US1 settings screens only for configuration (rules and roles are seeded without them)
- **US3 (Phase 5)**: depends on Foundational; T093 uses `reply_in_conversation()` (T071) and T096 needs the inbox page (T080), so run those two after US2
- **US4 (Phase 6)**: depends on Foundational (customers, documents, opening balances, vendors and money accounts all exist there); T126 touches US2/US3 templates, so run it after those phases
- **US5 (Phase 7)**: depends on US4 (vendor ledger rows come from invoice lines, reissues, cancellations and refunds; refund settlement needs `LineRefund`)
- **US6 (Phase 8)**: depends on US4 (sales and vendor-cost figures come from invoice lines, reissues and refunds); independent of US5, so US5 and US6 can run in parallel; T155 touches the US4 invoice detail template
- **Polish (Phase 9)**: depends on all six stories

### Story completion order

```text
Setup → Foundational → US1 ┐               ┌→ US5 ┐
                       US2 ├→ US4 (T126) ──┤      ├→ Polish
                       US3 ┘               └→ US6 ┘
```

### Within Each Phase

- Test tasks first; they MUST fail before implementation starts (Constitution IV)
- Models → services → views/JSON → templates/JS → seed and wiring
- Money services (T112–T116, T135, T148) each run in one `transaction.atomic()`, lock the rows they change and write an audit entry; none posts to a journal (there is none)

### Parallel Opportunities

- Setup: T004, T005, T007, T009, T010, T011, T012
- Foundational: tests T013–T023 all in parallel; then T025, T026, T027, T039, T041, T043, T044 alongside the model chain
- After Foundational: US1, US2 and US3 can be built by different people (different apps), except T093 and T096, which wait for T071/T080
- Within US2: tests T058–T065 in parallel; T067 and T077, T079, T082 alongside the main chain
- Within US3: tests T084–T089 in parallel; T092 and T095 alongside
- Within US4: tests T097–T106 in parallel; after T108, models T109 and T110 (separate files) and T111 in parallel; T107 any time
- Within US5: tests T129–T133 in parallel
- Within US6: tests T139–T145 in parallel; T146 and T153 in parallel
- Polish: T156–T160 and T163 in parallel

---

## Parallel Example: User Story 4

```bash
# Write all US4 tests together (they must fail):
Task: "Test derived invoice totals and status table in sales/tests/test_invoice_status.py"
Task: "Test confirm_invoice() worked example in sales/tests/test_confirm.py"
Task: "Test payments in sales/tests/test_payments.py"
Task: "Test reissue_line() in sales/tests/test_reissue.py"
Task: "Test refunds in sales/tests/test_refund.py"
Task: "Test cancel_invoice() in sales/tests/test_cancel.py"
Task: "Test VAT rules in sales/tests/test_vat.py"
Task: "Test customer ledger and invariants in sales/tests/test_customer_ledger.py"

# After T108 (Invoice / InvoiceLine), build the other sales models together:
Task: "Implement LineReissue and LineRefund in sales/models_changes.py"
Task: "Implement Payment, PaymentAllocation, CustomerRefundPayout in sales/models_payments.py"
Task: "Implement per-type details forms in sales/line_details.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 Setup → Phase 2 Foundational
2. Phase 3 US1 → validate quickstart 1.1–1.8 → demo sign-in, roles, settings and audit

### Incremental Delivery (Release 1)

1. Foundation + US1 → staff, roles and settings live
2. + US2 → WhatsApp/Messenger leads flowing into the pipeline, every chat synced and answered from the Conversations inbox
3. + US3 → customer profiles, documents, alerts and greetings
4. + US4 → invoicing, payments, reissues, refunds and the repeat-service list (first revenue on the platform)
5. + US5 → vendor dues
6. + US6 → expenses, expense report and profit & loss → Release 1 complete; run Polish and the full quickstart

### Parallel Team Strategy

1. Everyone: Setup + Foundational
2. Then: Developer A → US1, Developer B → US2, Developer C → US3
3. Then: A + C → US4 (largest story); after US4, B → US5 and C → US6 in parallel

---

## Notes

- [P] = different files, no dependency on unfinished tasks
- Commit after each task with a conventional prefix (`test:`, `feat:`, `fix:`) per the constitution
- Stop at any checkpoint to validate the story on its own
- Quotation, POS and inventory features are out of scope and must not be created
- Chart of accounts, journals, trial balance, bank reconciliation, cash/bank balances, balance sheet, cash flow statement, fixed assets and period close are out of scope and must not be created
- Automatic customer reminders (payment due, missing documents, travel date, visa status) are out of scope; only staff alerts and consent-based greetings are sent
