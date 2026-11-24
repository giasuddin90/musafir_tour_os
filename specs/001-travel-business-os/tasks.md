---

description: "Task list for Musafir Travel Business OS — Release 1 (Stories 1–6)"
---

# Tasks: Musafir Travel Business Operating System — Release 1

**Input**: Design documents from `/specs/001-travel-business-os/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Included. Constitution Principle IV (Test-First, NON-NEGOTIABLE) requires a failing test before
every implementation task. Each story's test tasks come first and MUST fail before its implementation starts.

**Scope**: Release 1 = the P1 stories US1–US6. P2/P3 stories (US7–US12) are out of scope for this task list
and get their own `/speckit-specify` → `/speckit-tasks` cycle later.

**Field citations**: model tasks cite fields as `data-model.md Entity.field`. The data model is the canonical
source for types, choices, nullability and validation; tasks restate a rule only when they narrow it.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (US1–US6)
- Paths follow plan.md and Constitution I: `core/` (project package + shared code), top-level `<app>/`, tests in `<app>/tests/`, `templates/` (`base.html`, `includes/`, `<app>/`), `static/` (`css/`, `js/`, `img/`, `vendor/`), `media/`
- Every model task includes the data-model.md conventions (Constitution VIII): `on_delete` and `related_name` on each relation, the named `UniqueConstraint`/`CheckConstraint`s, the listed indexes only, `blank=True` text instead of `null=True`, and *derived* values as queryset annotations/properties, never stored fields

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project skeleton, tooling and the page shell every story uses

- [ ] T001 Create the layout from plan.md: `manage.py` and root `conftest.py`; the project package `core/` (also an installed app); top-level Django apps `users`, `company`, `audit`, `customers`, `crm`, `messaging`, `vendors`, `sales`, `finance`, each with `apps.py`, `models.py`, `constants.py`, `services.py`, `forms.py`, `urls.py`, `views.py`, `admin.py`, `migrations/`, `tests/`; plus `templates/` (`includes/`, one folder per app), `static/` (`css/pages/`, `js/modules/`, `js/utils/`, `img/`, `vendor/`), `media/` (git-ignored), `docs/`, `requirements/`, `locale/`
- [ ] T002 Write pinned dependencies in requirements/base.txt (Django 5.2.x, django-environ, psycopg[binary] 3.x, celery 5.5.x, redis, phonenumbers, requests), requirements/development.txt (pytest, pytest-django, factory-boy, coverage, time-machine, responses, black, flake8, mypy, django-stubs) and requirements/production.txt (gunicorn), all with exact versions
- [ ] T003 Write core/env.py (the only place env vars are read, via django-environ) and core/settings.py as the only settings module, importing from core/env.py (`DEBUG`, `SECRET_KEY`, `DATABASE_URL`, `REDIS_URL`, `ALLOWED_HOSTS`, `EMAIL_*`, `SMS_PROVIDER`, `SITE_BASE_URL`), `MEDIA_ROOT = BASE_DIR / "media"`, `DATABASE_URL` defaulting to SQLite for development, with `TIME_ZONE="Asia/Dhaka"`, `LANGUAGE_CODE="en"`, `USE_I18N=True`, `AUTH_USER_MODEL="users.User"`, `MESSAGING_INBOUND_CHANNELS`, no password-reset URLs, secure cookie/HSTS settings when `DEBUG=False`; and commit .env.example listing every variable (research R4, R7, R20)
- [ ] T004 [P] Write Dockerfile and docker-compose.yml with services `web` (Gunicorn), `worker`, `beat`, `db` (PostgreSQL 16), `redis` (7), `nginx`; nginx config in docker/nginx.conf serves `/static/` only and never `media/documents/` (research R5, R21)
- [ ] T005 [P] Configure black, flake8 (setup.cfg), mypy with django-stubs, and pytest (`DJANGO_SETTINGS_MODULE=core.settings`, `--cov`, branch coverage) in pyproject.toml
- [ ] T006 Write core/celery.py (Celery app, `task_always_eager` when testing, empty beat schedule to be filled by stories), core/urls.py, core/wsgi.py, core/asgi.py
- [ ] T007 [P] Vendor Bootstrap 5.3.8 and Bootstrap Icons 1.13.1 into static/vendor/ with versioned folder names
- [ ] T008 Create templates/base.html — the only base: links the CSS files in order, loads `static/js/main.js` as `<script type="module">`, renders `<meta name="robots" content="noindex">`, one `<main>` landmark, and a `shell` block (sidebar + topbar + notifications bell from templates/includes/) that auth, print and share pages override; all strings in `{% translate %}`, no inline styles or scripts
- [ ] T009 [P] Create reusable partials in templates/includes/: sidebar.html, topbar.html, notifications_bell.html, card.html, table.html, modal.html, form_field.html, pagination.html, alert.html, empty_state.html, money.html, status_badge.html, history_timeline.html
- [ ] T010 [P] Write the CSS files static/css/tokens.css (one `:root` block with all colours, spacing, radii and the Bootstrap `--bs-*` overrides), base.css, components.css, layout.css and static/css/pages/print.css (classes only: no ID selectors, no `!important`, no hex outside tokens.css); and the JS entry static/js/main.js (imports the modules named in `data-module` attributes) with static/js/utils/api.js (`fetchJSON()` with CSRF header, loading/empty/error state helpers) and static/js/utils/dom.js
- [ ] T011 [P] Create the root conftest.py (db fixtures, frozen-time helper, console providers forced); each app keeps its factories in `<app>/tests/factories.py`
- [ ] T012 [P] Add `/healthz` (DB and Redis status, research R21) and `/robots.txt` (`Disallow: /`) views in core/views.py, routed in core/urls.py, and core/middleware.py adding `X-Robots-Tag: noindex` to every response including document downloads (Constitution IX; contracts/routes.md); write docs/SEO.md stating that Release 1 has no public pages and how that is enforced

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Base models, permissions, audit, money accounts, customers/vendors core and messaging core that every story uses

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Tests for Foundational (write first, must fail)

- [ ] T013 [P] Test base models (TimeStampedModel timestamps, SoftDeleteModel `objects` vs `all_objects`, UUIDModel keys) in core/tests/test_base_models.py
- [ ] T014 [P] Test gapless document numbers per branch and year, including two concurrent transactions, in core/tests/test_sequences.py
- [ ] T015 [P] Test the `bdt` filter (`৳1,50,000.00`, `bdt:0`) and Decimal `ROUND_HALF_UP` helpers in core/tests/test_money.py
- [ ] T016 [P] Test `visible_to(user)` for OWN, TEAM (multi-level reporting tree), BRANCH and COMPANY, and that out-of-scope detail URLs return 404, in users/tests/test_scope.py
- [ ] T017 [P] Test audit: field diffs with masked sensitive values, sign-in/sign-out/failed signals, explicit `record()`, and that the database trigger rejects UPDATE and DELETE on audit rows (on SQLite and on PostgreSQL), in audit/tests/test_audit.py
- [ ] T018 [P] Test money accounts: case-insensitive unique name, `money_account_for()` accepts only an active account allowed for the branch whose kind matches the payment method (CASH↔CASH, BANK_TRANSFER↔BANK, BKASH, NAGAD, CARD) and raises `ACCOUNT_METHOD_MISMATCH` otherwise, in finance/tests/test_money_accounts.py
- [ ] T019 [P] Test outbound sending rules (no consent → SKIPPED_NO_CONSENT, 24-hour window → free text, outside → template, no template → SMS fallback, retries ×5, failure logged to timeline + notification) with console providers in messaging/tests/test_send_rules.py
- [ ] T020 [P] Test customer matching (E.164 phone normalisation incl. `01…`, `+880…` and foreign numbers, email lower-case, passport/NID upper-case without spaces, single match links, conflicting identifiers create a DuplicateFlag and never merge) in customers/tests/test_matching.py
- [ ] T021 [P] Test notifications are created once per unread `dedupe_key` and marked read via the JSON endpoint in core/tests/test_notifications.py

### Implementation for Foundational

- [ ] T022 Implement `TimeStampedModel`, `SoftDeleteModel`, `UUIDModel` and `DocumentSequence` (data-model.md DocumentSequence.doc_type, DocumentSequence.branch, DocumentSequence.year, DocumentSequence.last_number) in core/models.py with migration
- [ ] T023 [P] Define shared `TextChoices` (ServiceType, PaymentMethod, DataLevel, Module) in core/constants.py and `DomainError` with stable `code` in core/exceptions.py
- [ ] T024 [P] Implement Decimal helpers in core/money.py and the `bdt` filter in core/templatetags/money.py (research R13)
- [ ] T025 Implement `next_document_number()` with `select_for_update` in core/services.py (contracts/services.md core.services)
- [ ] T026 Implement `Notification` (data-model.md Notification.user, Notification.kind, Notification.text, Notification.url, Notification.is_read, Notification.dedupe_key) in core/models.py, `notify()` in core/services.py, and `notifications` JSON endpoints in core/views_api.py (contracts/ajax.md notifications)
- [ ] T027 Implement `CompanyProfile` (data-model.md CompanyProfile.name, CompanyProfile.logo, CompanyProfile.trade_licence_no, CompanyProfile.iata_code, CompanyProfile.atab_no, CompanyProfile.address, CompanyProfile.phone, CompanyProfile.email, CompanyProfile.website), `Branch` (data-model.md Branch.name, Branch.code, Branch.address, Branch.phone, Branch.email, Branch.working_hours, Branch.is_active), `CompanySettings` (data-model.md CompanySettings.vat_enabled, CompanySettings.vat_rate, CompanySettings.lead_response_minutes, CompanySettings.follow_up_reminder_minutes, CompanySettings.passport_warning_months, CompanySettings.vendor_due_alert_days) and `MessageTemplate` (data-model.md MessageTemplate.key, MessageTemplate.channel, MessageTemplate.subject, MessageTemplate.body, MessageTemplate.whatsapp_template_name, MessageTemplate.is_active) in company/models.py with migration
- [ ] T028 Implement `get_settings()`, `get_profile()` and `render_template()` (placeholder validation per key) in company/services.py
- [ ] T029 Implement custom `User` with email sign-in (data-model.md User.email, User.full_name, User.mobile, User.password, User.role, User.is_active), `Role` (data-model.md Role.name, Role.group, Role.discount_limit_percent, Role.is_system), `RoleModuleScope` (data-model.md RoleModuleScope.role, RoleModuleScope.module, RoleModuleScope.data_level) and `StaffProfile` (data-model.md StaffProfile.user, StaffProfile.branch, StaffProfile.reports_to, StaffProfile.designation; narrows: reject reporting cycles) in users/models.py with migration
- [ ] T030 Implement `visible_scope()` and `team_user_ids()` (per-request cache) in users/services.py, `ScopedQuerySet.visible_to(user)` in core/querysets.py, and `ModulePermissionRequiredMixin` + `ScopedObjectMixin` (404 outside scope) in core/mixins.py (research R3)
- [ ] T031 Implement `AuditEntry` (data-model.md AuditEntry.actor, AuditEntry.action, AuditEntry.content_type, AuditEntry.object_id, AuditEntry.object_repr, AuditEntry.changes, AuditEntry.ip_address, AuditEntry.user_agent, AuditEntry.created_at) in audit/models.py, a separate reversible migration installing the trigger that blocks UPDATE/DELETE, one static SQL version per engine chosen by `schema_editor.connection.vendor` (PostgreSQL function + trigger; SQLite `RAISE(ABORT)` triggers), the `AuditedModel` mixin in audit/mixins.py, `record()` in audit/services.py and auth signal handlers in audit/signals.py (research R6)
- [ ] T032 Implement `MoneyAccount` (data-model.md MoneyAccount.name, MoneyAccount.kind, MoneyAccount.branch, MoneyAccount.is_active) with its named `UniqueConstraint` in finance/models.py with migration (no chart of accounts, journal or ledger app — research R18)
- [ ] T033 Implement `money_account_for()` in finance/services.py and the money-account settings screens in finance/views_settings.py, finance/urls.py and templates/finance/settings/money_account_*.html (contracts/services.md finance.services, contracts/routes.md Accounts)
- [ ] T034 Implement `Customer` (data-model.md Customer.customer_type, Customer.name, Customer.primary_phone, Customer.email, Customer.messenger_psid, Customer.whatsapp_id, Customer.address, Customer.city, Customer.country, Customer.date_of_birth, Customer.anniversary, Customer.corporate_contact_person, Customer.corporate_billing_email, Customer.owner (nullable = unassigned inbound contact), Customer.branch, Customer.merged_into, Customer.notes), `Traveller` (data-model.md Traveller.customer, Traveller.full_name, Traveller.gender, Traveller.date_of_birth, Traveller.passport_number, Traveller.passport_issue_date, Traveller.passport_expiry_date, Traveller.nationality, Traveller.nid_number, Traveller.relation), `Consent` (data-model.md Consent.customer, Consent.channel, Consent.status, Consent.source, Consent.recorded_by) and `DuplicateFlag` (data-model.md DuplicateFlag.customer_a, DuplicateFlag.customer_b, DuplicateFlag.matched_on, DuplicateFlag.status, DuplicateFlag.resolved_by, DuplicateFlag.resolved_at) in customers/models.py, with normalisers in customers/normalise.py
- [ ] T035 Implement `find_matches()`, `get_or_create_from_contact()`, `has_consent()` and `record_consent()` in customers/services.py (research R12)
- [ ] T036 [P] Implement `Vendor` (data-model.md Vendor.name, Vendor.vendor_type, Vendor.contact_person, Vendor.phone, Vendor.email, Vendor.address, Vendor.default_payment_days, Vendor.notes, Vendor.is_active) in vendors/models.py so sales lines can reference vendors
- [ ] T037 Implement `ChannelAccount` (data-model.md ChannelAccount.channel, ChannelAccount.display_name, ChannelAccount.external_id, ChannelAccount.branch, ChannelAccount.env_prefix, ChannelAccount.is_active), `Conversation` (data-model.md Conversation.channel_account, Conversation.contact_external_id, Conversation.contact_name, Conversation.customer, Conversation.branch; constraint `messaging_conversation_one_per_contact`), `ConversationRead` (data-model.md ConversationRead.conversation, ConversationRead.user, ConversationRead.last_read_at), `Interaction` (data-model.md Interaction.customer, Interaction.lead, Interaction.conversation, Interaction.channel, Interaction.direction, Interaction.message_type, Interaction.author, Interaction.body, Interaction.documents, Interaction.provider_message_id, Interaction.delivery_status, Interaction.occurred_at, Interaction.edited_at, Interaction.deleted_by_customer_at; constraint `messaging_interaction_once_per_message`, index `messaging_interaction_conv_time`) and `OutboundMessage` (data-model.md OutboundMessage.customer, OutboundMessage.interaction, OutboundMessage.template, OutboundMessage.channel, OutboundMessage.rendered_body, OutboundMessage.context_object, OutboundMessage.status, OutboundMessage.attempts, OutboundMessage.last_error, OutboundMessage.sent_at, OutboundMessage.fallback_of, OutboundMessage.scheduled_for; with the conditional `messaging_outboundmessage_once_per_occasion` constraint) in messaging/models.py (`Interaction.lead` added as a nullable FK once crm exists — create it as a string reference `"crm.Lead"`)
- [ ] T038 [P] Implement provider interfaces and dev providers in messaging/providers/base.py (`InboundChannel`, `OutboundChannel`, `SendResult`, `InboundMessage`), messaging/providers/console.py, messaging/providers/sms.py (`SmsProvider`, `ConsoleSmsProvider`, HTTP adapter selected by `SMS_PROVIDER`) and messaging/providers/email.py (contracts/providers.md)
- [ ] T039 Implement `send_to_customer()`, `log_interaction()` and `timeline()` in messaging/services.py and the retried `send_outbound_message` task in messaging/tasks.py (contracts/providers.md sending rules)
- [ ] T040 [P] Implement the log filter that redacts passport/NID patterns in core/logging.py and wire it into `LOGGING` in core/settings.py (research R5)
- [ ] T041 [P] Write factory_boy factories for every foundational model in core/tests/factories.py, users/tests/factories.py, company/tests/factories.py, customers/tests/factories.py, vendors/tests/factories.py, finance/tests/factories.py, messaging/tests/factories.py
- [ ] T042 Write `seed_release1` (nine roles with module scopes and custom permissions from research R3, incl. `view_unassigned_conversation` for Sales Manager and Customer Support, the expense categories from spec FR-055a, English message templates, `--demo` data from quickstart.md incl. the four money accounts and no invoices or expenses) in core/management/commands/seed_release1.py

**Checkpoint**: Foundation ready — `pytest core/tests users/tests audit/tests finance/tests customers/tests messaging/tests` passes

---

## Phase 3: User Story 1 - Set up the company and control who sees what (Priority: P1) 🎯 MVP

**Goal**: Owner configures company, branches, staff, roles and VAT; staff sign in with email + password and see only what their role allows; the super admin resets passwords; every change is audited.

**Independent Test**: spec.md US1 independent test; quickstart.md scenarios 1.1–1.8.

### Tests for User Story 1 (write first, must fail)

- [ ] T043 [P] [US1] Test sign-in by email + password, 10 failures in 15 minutes locks the email+IP for 15 minutes, no forgot-password route exists, own password change needs the current password, in users/tests/test_auth.py
- [ ] T044 [P] [US1] Test super-admin password reset (only `reset_password`, ends the user's other sessions, audit PASSWORD_RESET without the password) and deactivation blocked while the user owns open work, in users/tests/test_admin_flows.py
- [ ] T045 [P] [US1] Test settings views (company, preferences, branches, templates, users, roles, channels) for permissions, CSRF and 375 px-safe templates in company/tests/test_views.py and users/tests/test_settings_views.py
- [ ] T046 [P] [US1] Test the audit viewer filters and company-only access, and that the menu shows only permitted modules (US1-1), in audit/tests/test_views.py

### Implementation for User Story 1

- [ ] T047 [US1] Implement `reset_password()`, `register_failed_sign_in()`, `is_sign_in_locked()` and `can_deactivate()` in users/services.py (contracts/services.md users.services)
- [ ] T048 [US1] Implement sign-in (with lockout), sign-out, `/me/` and `/me/password/` views, forms and URLs in users/views.py, users/forms.py, users/urls.py with templates/users/sign_in.html, templates/users/me.html, templates/users/password_change.html (contracts/routes.md Auth)
- [ ] T049 [US1] Implement staff user list/create/edit/deactivate and `/settings/users/<id>/reset-password/` in users/views_settings.py with templates/users/settings/user_list.html, user_form.html, reset_password.html
- [ ] T050 [US1] Implement the roles screen (module actions grid + data level per module + discount limit) in users/views_settings.py and templates/users/settings/role_form.html
- [ ] T051 [P] [US1] Implement company profile, preferences (VAT on/off + rate, SLA and alert windows), branches with working hours and message templates screens in company/views.py, company/forms.py, company/urls.py and templates/company/*.html
- [ ] T052 [P] [US1] Implement the audit trail viewer with filters by user, object, action and date in audit/views.py and templates/audit/audit_list.html
- [ ] T053 [US1] Build the permission-driven sidebar menu in core/templatetags/menu.py and templates/includes/sidebar.html
- [ ] T054 [P] [US1] Create the printable company header partial (logo, branch address, trade licence, IATA/ATAB) in templates/includes/company_header.html

**Checkpoint**: US1 is fully usable — quickstart.md 1.1–1.8 pass

---

## Phase 4: User Story 2 - Capture every lead and work it to a result (Priority: P1)

**Goal**: WhatsApp and Messenger messages become leads automatically; staff add other leads by hand; leads move through the pipeline, are assigned and reassigned, scored by hand and followed up.

**Independent Test**: spec.md US2 independent test; quickstart.md scenarios 2.1–2.21.

### Tests for User Story 2 (write first, must fail)

- [ ] T055 [P] [US2] Test lead stage rules (any open ⇄ open, LOST needs reason, reopen needs `reopen_lead`, one open lead per customer + service, `first_response_at`, `crm_lead_owner_or_auto_source` allows a null owner only for WhatsApp/Messenger leads) in crm/tests/test_models.py
- [ ] T056 [P] [US2] Test assignment rules (priority, service/branch match, round-robin rotation under lock, fixed user) and no-response reassignment with working-hours pause using frozen time in crm/tests/test_assignment.py
- [ ] T057 [P] [US2] Test follow-up reminders before due and the overdue notification (overdue derived from `status` + `due_at`, sent once per follow-up) in crm/tests/test_followups.py
- [ ] T058 [P] [US2] Test webhooks: GET verify-token handshake, POST signature check (403, nothing stored), idempotent provider message ids, status callbacks, STOP keyword withdraws consent without a lead, ingest creates/links customer and lead, using recorded Meta payload fixtures in messaging/tests/test_webhooks.py and messaging/tests/fixtures/meta/
- [ ] T150 [P] [US2] Test conversation sync with recorded Meta fixtures: one conversation per (account, contact), messages ordered by sender time even when delivered out of order, a re-delivered message stored once, media creates `MessageAttachment(PENDING)` and `download_message_media` stores it under `media/messages/` (not the vault), unsupported types stored with a label, Messenger echo stored as "Sent outside the system" (and not duplicated when it echoes a dashboard reply), customer edit/delete keep the original body, WhatsApp statuses move forward only, Messenger delivery/read watermarks mark earlier outbound messages, failed status stores the error and notifies the sender, in messaging/tests/test_conversations.py
- [ ] T151 [P] [US2] Test `reply_in_conversation()` under frozen time: text/image/PDF inside the 24-hour window → QUEUED then SENT with provider id; free text after 24 h → `REPLY_WINDOW_CLOSED`; WhatsApp template outside the window allowed, Messenger template → `TEMPLATE_UNSUPPORTED`; STOP sender → `CONSENT_WITHDRAWN`; retryable errors retry ×5 then FAILED, `retry_reply()` re-queues; reply sets the lead's `first_response_at`; replying to an unassigned conversation takes it; `take_conversation()` race → `ALREADY_ASSIGNED`; staff edit/delete of a channel message is refused, in messaging/tests/test_reply.py
- [ ] T152 [P] [US2] Test the inbox views and JSON contracts `inbox-poll`, `conversation-poll`, `conversation-reply`, `conversation-retry`, `conversation-presence`, `conversation-take` (shapes and error codes from contracts/ajax.md): own/team/company scope, unassigned only with `view_unassigned_conversation`, out-of-scope id → 404, filters and `?q=` search, unread per user and mark-read on open/poll, reassigning the lead moves the conversation to the new owner, attachment download needs scope, one notification per unread conversation, no edit/delete routes exist, pages work without JS, in messaging/tests/test_inbox_views.py
- [ ] T059 [P] [US2] Test lead views and JSON contracts `lead-move`, `lead-score`, `customer-search`, `duplicate-check` (shapes and error codes from contracts/ajax.md) in crm/tests/test_views.py

### Implementation for User Story 2

- [ ] T060 [P] [US2] Implement `Lead` (data-model.md Lead.customer, Lead.contact_name, Lead.contact_phone, Lead.contact_email, Lead.source, Lead.referral_by, Lead.campaign_tag, Lead.service, Lead.destination, Lead.travel_date, Lead.travellers_count, Lead.budget, Lead.stage, Lead.score, Lead.score_source, Lead.owner, Lead.branch, Lead.assigned_at, Lead.first_response_at, Lead.loss_reason, Lead.loss_note, Lead.closed_at), `LeadStageChange` (data-model.md LeadStageChange.lead, LeadStageChange.from_stage, LeadStageChange.to_stage, LeadStageChange.changed_by, LeadStageChange.reason, LeadStageChange.previous_owner, LeadStageChange.new_owner), `LossReason` (data-model.md LossReason.name, LossReason.is_active, LossReason.sort_order), `AssignmentRule` (data-model.md AssignmentRule.name, AssignmentRule.priority, AssignmentRule.service, AssignmentRule.branch, AssignmentRule.strategy, AssignmentRule.pool, AssignmentRule.last_assigned_index, AssignmentRule.response_minutes, AssignmentRule.is_active) and `FollowUp` (data-model.md FollowUp.lead, FollowUp.customer, FollowUp.assigned_to, FollowUp.due_at, FollowUp.channel, FollowUp.note, FollowUp.status, FollowUp.reminded_at, FollowUp.completed_at, FollowUp.outcome) in crm/models.py with choices in crm/constants.py
- [ ] T061 [P] [US2] Implement `InboundEvent` (data-model.md InboundEvent.channel_account, InboundEvent.kind, InboundEvent.provider_event_id, InboundEvent.raw_payload, InboundEvent.received_at, InboundEvent.processed_at, InboundEvent.status, InboundEvent.error) in messaging/models.py
- [ ] T062 [US2] Implement `create_manual_lead()`, `assign_lead()`, `reassign_unanswered_leads()`, `move_stage()`, `on_invoice_confirmed()`, `send_follow_up_reminders()` and `notify_overdue_follow_ups()` in crm/services.py, plus `FollowUp.objects.overdue(now)` (research R10, R11)
- [ ] T063 [US2] Implement `WhatsAppCloudChannel` and `MessengerChannel` (handshake, HMAC-SHA256 signature, parse incl. echo/edit/delete and unsupported types, statuses incl. Messenger watermarks, send_text, send_template, send_media, fetch_media, window_ends_at; secrets from env via `env_prefix`) in messaging/providers/whatsapp_cloud.py and messaging/providers/messenger.py (contracts/webhooks.md, research R8)
- [ ] T064 [US2] Implement CSRF-exempt webhook views and URLs in messaging/views_webhooks.py, the `process_inbound_event` task in messaging/tasks.py, and `ingest_inbound_message()` in crm/services.py — gets or creates the `Conversation`, appends the message to it, leaves the owner null when no rule assigns one (contracts/webhooks.md processing rules)
- [ ] T065 [US2] Register CRM beat jobs (`reassign_unanswered_leads`, `send_follow_up_reminders`, `notify_overdue_follow_ups` every 5 min) in crm/tasks.py and core/celery.py
- [ ] T066 [US2] Implement lead list (filters + search), board, quick manual entry with live duplicate check, detail, edit, assign, lose and reopen views in crm/views.py, crm/forms.py, crm/urls.py and templates/crm/*.html (contracts/routes.md CRM)
- [ ] T067 [US2] Implement `lead-move` and `lead-score` JSON views in crm/views_api.py and the Kanban module with native drag-and-drop plus keyboard "Move to stage" menu in static/js/modules/kanban.js, on top of a plain "Move to stage" form that works without JS
- [ ] T068 [P] [US2] Implement `customer-search` and `duplicate-check` JSON views in customers/views_api.py and static/js/modules/search.js
- [ ] T069 [US2] Implement follow-up list (mine/team, overdue first), create and done views in crm/views.py and templates/crm/followups.html
- [ ] T070 [P] [US2] Implement settings screens for assignment rules, loss reasons and channel accounts (env prefix only, no secrets) in crm/views_settings.py, messaging/views_settings.py and their templates
- [ ] T071 [P] [US2] Write the `simulate_inbound` management command used by quickstart 2.1 and 2.12–2.21 (`--text`, `--image <path>`, `--document <path>`, `--status sent|delivered|read|failed --message-id`, `--echo`, `--edit`, `--sent-at` for out-of-order and window tests; signs the payload like Meta) in messaging/management/commands/simulate_inbound.py

- [ ] T153 [US2] Implement `MessageAttachment` (data-model.md MessageAttachment.interaction, MessageAttachment.kind, MessageAttachment.provider_media_id, MessageAttachment.file, MessageAttachment.original_name, MessageAttachment.mime_type, MessageAttachment.size_bytes, MessageAttachment.download_status, MessageAttachment.saved_document — add the `saved_document` FK in the US3 migration once `CustomerDocument` exists) in messaging/models.py, and `ConversationQuerySet.with_inbox_fields(user)` (derived owner, last message, last inbound, window end, unread count) and `visible_to(user)` incl. unassigned in messaging/querysets.py (data-model.md Conversation derived fields, research R25)
- [ ] T154 [US2] Implement `get_or_create_conversation()`, `inbox()`, `conversation_messages()`, `mark_read()`, `unread_total()`, `reply_in_conversation()`, `retry_reply()`, `add_note()`, `apply_delivery_status()`, `apply_inbound_change()`, `set_presence()`/`presence()` (Django cache, 30 s) in messaging/services.py and `take_conversation()` in crm/services.py (contracts/services.md, contracts/providers.md reply rules)
- [ ] T155 [US2] Implement the `process_status_event` and `download_message_media` (retry ×5) tasks and extend `send_outbound_message` for conversation replies (text, media, template; stores provider id; FAILED + notify on final failure) in messaging/tasks.py (research R2, R25)
- [ ] T156 [US2] Implement the Conversations inbox pages — list with filters and search, conversation page with history ("Load earlier"), lead/customer summary, reply form (text, file, template picker when the window is closed, window countdown), internal note form, take/assign, retry and attachment download — in messaging/views_inbox.py, messaging/forms.py, messaging/urls.py, templates/messaging/inbox.html, templates/messaging/conversation.html and the shared message partial templates/messaging/includes/message.html (contracts/routes.md Messaging); every action works as a plain form POST
- [ ] T157 [US2] Implement the inbox JSON views in messaging/views_api.py and static/js/modules/inbox.js (15 s list/badge poll, 5 s conversation poll with `after`/`status_since` cursors, pause on hidden tab, 60 s back-off, optimistic reply with status ticks, "X is typing" from presence, loading/empty/error states) plus static/css/pages/inbox.css and the "Inbox" sidebar entry with unread badge in templates/includes/sidebar.html (contracts/ajax.md Conversations inbox)

**Checkpoint**: US1 + US2 work — quickstart.md 2.1–2.21 pass (2.19 "Save to documents" after T159 in US3)

---

## Phase 5: User Story 3 - See a customer's full picture in seconds (Priority: P1)

**Goal**: One customer profile with details, travellers, documents, timeline, consent, opening balance and ledger balance; passport-expiry alerts and consent-aware birthday/anniversary greetings (no automatic customer reminders).

**Independent Test**: spec.md US3 independent test; quickstart.md scenarios 3.1 and 3.4–3.9 (3.2–3.3 need US4 invoices).

### Tests for User Story 3 (write first, must fail)

- [ ] T072 [P] [US3] Test document upload (PDF/JPEG/PNG by magic bytes, ≤ 10 MB, stored under `media/documents/` with UUID names, served only with `view_identity_documents` + scope, masked passport/NID for others) in customers/tests/test_documents.py
- [ ] T073 [P] [US3] Test customer opening balance as the first customer-ledger row in both directions, collectability and customer-credit effect in customers/tests/test_opening_balance.py
- [ ] T074 [P] [US3] Test merge (moves leads, travellers, documents, interactions, conversations, invoices, payments, opening balances; soft-deletes the duplicate with pointer) and duplicate-flag resolution in customers/tests/test_merge.py
- [ ] T075 [P] [US3] Test passport-expiry alerts and birthday/anniversary greetings with consent and 24-hour rules under frozen time in customers/tests/test_alerts.py
- [ ] T076 [P] [US3] Test profile view (timeline order, balance, consent panel, support-role restrictions) and reply-on-channel view in customers/tests/test_views.py
- [ ] T158 [P] [US3] Test "Save to documents": an inbound PDF/image attachment becomes a `CustomerDocument` with the chosen type and traveller, linked by `saved_document`, saved only once (`ALREADY_SAVED`), needs `customers.add_customerdocument` + scope, and the vault copy follows the vault's identity-document rules, in messaging/tests/test_save_attachment.py

### Implementation for User Story 3

- [ ] T077 [P] [US3] Implement `CustomerDocument` (data-model.md CustomerDocument.customer, CustomerDocument.traveller, CustomerDocument.doc_type, CustomerDocument.file, CustomerDocument.original_name, CustomerDocument.content_type, CustomerDocument.size_bytes, CustomerDocument.expiry_date, CustomerDocument.uploaded_by) with upload validators in customers/models.py and customers/validators.py
- [ ] T078 [P] [US3] Implement `CustomerOpeningBalance` (data-model.md CustomerOpeningBalance.customer, CustomerOpeningBalance.direction, CustomerOpeningBalance.amount, CustomerOpeningBalance.as_of_date, CustomerOpeningBalance.note, CustomerOpeningBalance.created_by) in customers/models.py
- [ ] T079 [US3] Implement `create_opening_balance()` (research R18), `merge_customers()`, `customers_with_passport_expiring()` and `service_history()` (returns an empty list until sales is installed, then calls `sales.services.lines_for_customer`) in customers/services.py
- [ ] T080 [US3] Implement customer list/search, create (duplicate check + optional opening balance), 360° profile, edit, travellers, document upload/view, consent and ledger views in customers/views.py, customers/forms.py, customers/urls.py and templates/customers/*.html (contracts/routes.md Customers)
- [ ] T081 [P] [US3] Implement duplicate list, merge and not-duplicate views in customers/views_duplicates.py and templates/customers/duplicates.html
- [ ] T082 [US3] Implement reply-on-original-channel / log call / note view in messaging/views.py (replies call `reply_in_conversation()` from T154, so the reply also appears in the inbox) with the timeline partial templates/messaging/timeline.html (conversation messages, notes and calls in one date-ordered list, shared message partial from T156) and static/js/modules/timeline.js
- [ ] T083 [US3] Implement `passport_expiry_alerts` in customers/tasks.py and `send_occasion_greetings` in messaging/tasks.py, registered in core/celery.py (research R2)
- [ ] T084 [P] [US3] Implement the `customer-travellers` JSON view (with passport warning flag) in customers/views_api.py
- [ ] T159 [US3] Implement `add_document()` in customers/services.py, the `saved_document` FK migration, `save_attachment_to_vault()` in messaging/services.py and the "Save to documents" form on the conversation page (POST `/inbox/<uuid>/attachments/<id>/save/`) in messaging/views_inbox.py and templates/messaging/includes/message.html (FR-019g)

**Checkpoint**: US1–US3 work — quickstart.md 3.1, 3.4–3.9 and 2.19 pass

---

## Phase 6: User Story 4 - Sell services on one simple invoice, including refunds and reissues (Priority: P1)

**Goal**: One invoice per booking with direct and vendor lines; save as draft / save and send / save and receive payment; automatic statuses; reissue, refund and cancellation on the line; payments, receipts, refund notes, customer credit; VAT when enabled. No quotations, POS or inventory.

**Independent Test**: spec.md US4 independent test; quickstart.md scenarios 4.1–4.18 and 3.2–3.3.

### Tests for User Story 4 (write first, must fail)

- [ ] T085 [P] [US4] Test the derived figures — `Invoice.objects.with_totals()` and `invoice.totals` give the same subtotal, VAT, total, settled, balance, status (research R14 table: DRAFT, UNPAID, PARTIALLY_PAID, PAID, CANCELLED, REFUNDED) and `is_overdue`; `InvoiceLine.objects.with_amounts()` gives line totals, profit and the derived line status, including a rejected refund returning the line to its previous status — in sales/tests/test_invoice_status.py (runs on SQLite and PostgreSQL)
- [ ] T086 [P] [US4] Test `confirm_invoice()` with the worked example (total ৳83,000, ABC owed ৳72,000, profits ৳8,000 + ৳3,000), number assignment, VAT snapshot, lead → WON, "vendor cost missing" lines, "Save and receive payment" in one transaction, in sales/tests/test_confirm.py
- [ ] T087 [P] [US4] Test payments: partial, multi-invoice allocation, overpayment → customer credit, paying with customer credit, opening-balance allocation, duplicate reference warning, receipt numbers, in sales/tests/test_payments.py
- [ ] T088 [P] [US4] Test `reissue_line()` (US4-6: total ৳89,500, balance ৳6,500, PARTIALLY_PAID, ABC owed ৳77,000, history kept, repeated reissues) in sales/tests/test_reissue.py
- [ ] T089 [P] [US4] Test refunds with research R15 formulas: US4-7 example (customer ৳70,000, vendor pending ৳65,000, profit ৳3,000), refund before full payment, direct service, charge/vendor-amount limits, approval rules (`approve_refund`, requester ≠ approver), rejection restores status, payout vs keep as credit, in sales/tests/test_refund.py
- [ ] T090 [P] [US4] Test `cancel_invoice()` (only with nothing settled, vendor cost reversal, vendor cancellation charge stays owed, confirmed invoices not editable/deletable) in sales/tests/test_cancel.py
- [ ] T091 [P] [US4] Test VAT on confirm, on reissue charges and reversal on refunds, and that toggling VAT never changes confirmed invoices (US4-9, FR-014a, FR-038a) in sales/tests/test_vat.py
- [ ] T092 [P] [US4] Test sales views and JSON contracts (`service-search`, `vendor-search`, `invoice-price`, `reissue-preview`, `refund-preview`, `payment-duplicate-check`), cost/profit hidden without `view_cost_price` on page, print and share link, discount limit, and 404 for `/quotations/`, `/pos/`, `/inventory/`, in sales/tests/test_views.py
- [ ] T093 [P] [US4] Test `customer_ledger()` rows and signs from research R18 (opening balance, invoice, reissue, refund, cancellation, payment, customer-credit payment = no row, payout) and write the balance invariant helper (each customer's and vendor's balance = sum of its ledger rows) used after every money test, in sales/tests/test_customer_ledger.py and core/tests/invariants.py

### Implementation for User Story 4

- [ ] T094 [P] [US4] Implement `ServiceItem` (data-model.md ServiceItem.name, ServiceItem.service_type, ServiceItem.default_price, ServiceItem.default_vendor, ServiceItem.is_active, ServiceItem.sort_order) in sales/models.py and the service list settings screens in sales/views_settings.py with templates/sales/settings/service_*.html
- [ ] T095 [US4] Implement `Invoice` (data-model.md Invoice.number, Invoice.customer, Invoice.lead, Invoice.branch, Invoice.owner, Invoice.issue_date, Invoice.due_date, Invoice.state, Invoice.vat_applies, Invoice.vat_rate_snapshot, Invoice.cancelled_at, Invoice.cancelled_by, Invoice.cancel_reason, Invoice.confirmed_at, Invoice.confirmed_by, Invoice.share_token_issued_at, Invoice.notes), `InvoiceLine` (data-model.md InvoiceLine.invoice, InvoiceLine.position, InvoiceLine.service_item, InvoiceLine.service_type, InvoiceLine.description, InvoiceLine.pnr, InvoiceLine.ticket_no, InvoiceLine.details, InvoiceLine.travellers, InvoiceLine.travel_date, InvoiceLine.quantity, InvoiceLine.unit_price, InvoiceLine.discount, InvoiceLine.vat_amount, InvoiceLine.vendor, InvoiceLine.vendor_cost, InvoiceLine.vendor_reference, InvoiceLine.vendor_cost_due_date, InvoiceLine.vendor_cancellation_charge) and `Instalment` (data-model.md Instalment.invoice, Instalment.due_date, Instalment.amount) with the `with_totals()` / `with_amounts()` querysets and `totals` properties giving the derived values (data-model.md Invoice.subtotal, Invoice.discount_total, Invoice.reissue_total, Invoice.refund_reversal_total, Invoice.vat_amount, Invoice.total, Invoice.amount_settled, Invoice.balance_due, Invoice.status, Invoice.is_overdue; data-model.md InvoiceLine.line_total, InvoiceLine.current_total, InvoiceLine.current_vendor_cost, InvoiceLine.profit, InvoiceLine.status — annotations, never stored) and the named index `sales_line_type_travel_idx` on (`service_type`, `travel_date`) for the repeat-service list (data-model.md InvoiceLine.travel_date, research R24) in sales/models.py and choices in sales/constants.py
- [ ] T096 [P] [US4] Implement `LineReissue` (data-model.md LineReissue.line, LineReissue.reissued_on, LineReissue.old_details, LineReissue.new_details, LineReissue.new_travel_date, LineReissue.vendor_cost, LineReissue.customer_charge, LineReissue.vat_amount, LineReissue.reason, LineReissue.created_by) and `LineRefund` (data-model.md LineRefund.line, LineRefund.status, LineRefund.reason, LineRefund.refund_charge, LineRefund.vendor_refund_amount, LineRefund.revenue_reversed, LineRefund.vat_reversed, LineRefund.paid_for_line, LineRefund.customer_refund_amount, LineRefund.customer_settlement, LineRefund.vendor_refund_status, LineRefund.vendor_refund_settled_on, LineRefund.vendor_refund_method, LineRefund.vendor_refund_account, LineRefund.vendor_refund_reference, LineRefund.requested_by, LineRefund.approved_by, LineRefund.approved_at, LineRefund.rejected_reason) in sales/models.py
- [ ] T097 [P] [US4] Implement `Payment` (data-model.md Payment.number, Payment.customer, Payment.amount, Payment.received_on, Payment.method, Payment.receiving_account, Payment.reference, Payment.received_by, Payment.branch, Payment.share_token_issued_at; unallocated amount derived), `PaymentAllocation` (data-model.md PaymentAllocation.payment, PaymentAllocation.invoice, PaymentAllocation.opening_balance, PaymentAllocation.amount) and `CustomerRefundPayout` (data-model.md CustomerRefundPayout.number, CustomerRefundPayout.refund, CustomerRefundPayout.customer, CustomerRefundPayout.amount, CustomerRefundPayout.paid_on, CustomerRefundPayout.method, CustomerRefundPayout.paying_account, CustomerRefundPayout.reference, CustomerRefundPayout.paid_by, CustomerRefundPayout.share_token_issued_at) in sales/models.py
- [ ] T098 [P] [US4] Implement one details form per service type validating `data-model.md InvoiceLine.details` and filling the `pnr` / `ticket_no` columns for air tickets (AIR_TICKET, VISA, HOTEL, TOUR/HAJJ_UMRAH, MEDICAL, STUDY, OTHER) in sales/line_details.py
- [ ] T099 [US4] Implement `price_invoice()`, `save_draft()`, `confirm_invoice()` and `set_vendor_cost()` (lead WON via crm.services, optional payment and share in the same transaction) in sales/services.py (research R14, R18)
- [ ] T100 [US4] Implement `record_payment()` (receiving account checked with `finance.services.money_account_for()`), `customer_balance()`, `customer_credit()` and `customer_ledger()` in sales/services.py (research R18)
- [ ] T101 [US4] Implement `reissue_line()` in sales/services.py (research R16)
- [ ] T102 [US4] Implement `request_refund()`, `approve_refund()`, `reject_refund()` and `pay_out_customer_refund()` in sales/services.py (research R15)
- [ ] T103 [US4] Implement `cancel_invoice()`, `notify_overdue_invoices()`, `lines_for_customer()` and `share_link()` in sales/services.py and the nightly `notify_overdue_invoices` task in sales/tasks.py registered in core/celery.py
- [ ] T104 [US4] Implement the single invoice screen (customer header, line formset with per-type details, travellers, vendor + cost for `view_cost_price`, totals, due date, instalments, buttons draft/send/pay with inline payment panel), draft edit/delete and confirm views in sales/views.py, sales/forms.py, sales/urls.py and templates/sales/invoice_form.html (research R19, contracts/routes.md Sales)
- [ ] T105 [US4] Implement `service-search`, `vendor-search` and `invoice-price` JSON views in sales/views_api.py and the invoice-screen module (service type-ahead, defaults, traveller picker, live totals, payment panel) in static/js/modules/invoice.js
- [ ] T106 [US4] Implement the invoice list (status/overdue/service/owner/branch/"vendor cost missing" filters, search by number, customer, PNR, ticket no.) and invoice detail page with line cards, status badges and history timeline in sales/views.py, templates/sales/invoice_list.html and templates/sales/invoice_detail.html
- [ ] T107 [US4] Implement reissue and refund modals with live previews (`reissue-preview`, `refund-preview` JSON views) in sales/views.py, sales/views_api.py, templates/sales/modals/reissue.html, templates/sales/modals/refund.html and static/js/modules/line-actions.js
- [ ] T108 [US4] Implement refunds list (awaiting approval, vendor refunds pending), approve, reject and customer pay-out views, plus general customer-credit pay-out, in sales/views_refunds.py and templates/sales/refunds/*.html
- [ ] T109 [US4] Implement invoice cancellation (reason + vendor cancellation charge per line) and the vendor-cost fill-in/correction view `/invoices/<uuid>/lines/<line-id>/vendor-cost/` in sales/views.py with templates/sales/cancel.html and templates/sales/vendor_cost.html
- [ ] T110 [US4] Implement payment create (allocations, customer credit, opening balance), list, detail and `payment-duplicate-check` JSON in sales/views_payments.py, sales/views_api.py and templates/sales/payments/*.html
- [ ] T111 [US4] Implement print templates for invoice, receipt and refund note (one layout, per-type detail rows, never vendor/cost/profit) in templates/sales/print/invoice.html, receipt.html, refund_note.html — each extends base.html, overrides the `shell` block and adds static/css/pages/print.css
- [ ] T112 [US4] Implement signed share pages `/s/i/`, `/s/r/`, `/s/n/` (private: `noindex`, `Cache-Control: private, no-store`) in sales/views_public.py with templates/sales/public/*.html and `share_document()` in messaging/services.py with the DOCUMENT_READY template path outside the 24-hour window (research R8, R19)
- [ ] T113 [US4] Wire sales into earlier stories: "Create invoice" buttons and bookings/credit panels on templates/customers/profile.html and templates/crm/lead_detail.html, and `service_history()` now reading `sales.services.lines_for_customer` in customers/services.py
- [ ] T114 [P] [US4] Test `sales.services.repeat_candidates()` and `customers.services.due_for_repeat()` (FR-029: CONFIRMED line of the chosen type with travel date in the chosen month; refunded and cancelled lines excluded; latest line per customer; owner and consent shown; OWN/TEAM/BRANCH scope; no N+1 — fixed query count; runs on SQLite and PostgreSQL) and the `/customers/repeat/` view (default month = same month last year; "Add follow-up" opens the follow-up form and sends nothing) in customers/tests/test_repeat.py
- [ ] T115 [US4] Implement `repeat_candidates()` in sales/services.py (latest line per customer via `Subquery` + `OuterRef`, no `DISTINCT ON`, `Invoice.objects.visible_to(user)` — research R24), `due_for_repeat()` in customers/services.py (`select_related` customer and owner, one `prefetch_related` for consent), and the repeat-service list view (service + month filters, default same month last year, "Add follow-up" per row) in customers/views.py with templates/customers/repeat.html (contracts/routes.md Customers)

**Checkpoint**: US1–US4 work — quickstart.md 4.1–4.18 and 3.2–3.3 pass; balance invariants hold

---

## Phase 7: User Story 5 - Know what we owe every vendor (Priority: P1)

**Goal**: Vendor directory with opening balances, vendor ledger filled from sales, vendor payments, vendor refunds received or adjusted, dues list with alerts.

**Independent Test**: spec.md US5 independent test (balance ৳27,000); quickstart.md scenarios 5.1–5.9.

### Tests for User Story 5 (write first, must fail)

- [ ] T116 [P] [US5] Test vendor ledger rows and signs (research R17 table) and the balance with the US5 independent-test numbers (opening ৳100,000 + ৳72,000 + ৳40,000 − ৳150,000 − pending ৳35,000 = ৳27,000) and both opening-balance directions in vendors/tests/test_ledger.py
- [ ] T117 [P] [US5] Test vendor payments (allocations ≤ unpaid cost, unallocated applied oldest-first for display, duplicate reference warning across customer and vendor payments) in vendors/tests/test_payments.py
- [ ] T118 [P] [US5] Test vendor refund settlement RECEIVED (recorded against the chosen money account; ledger row + amount) and ADJUSTED (reduces balance owed) in vendors/tests/test_refund_settlement.py
- [ ] T119 [P] [US5] Test dues list ordering and `alert_vendor_dues` within `vendor_due_alert_days` under frozen time in vendors/tests/test_dues.py
- [ ] T120 [P] [US5] Test vendor views require `view_cost_price` for ledger and dues pages and every ledger row links to its invoice line or payment in vendors/tests/test_views.py

### Implementation for User Story 5

- [ ] T121 [P] [US5] Implement `VendorOpeningBalance` (data-model.md VendorOpeningBalance.vendor, VendorOpeningBalance.direction, VendorOpeningBalance.amount, VendorOpeningBalance.as_of_date, VendorOpeningBalance.note, VendorOpeningBalance.created_by), `VendorPayment` (data-model.md VendorPayment.number, VendorPayment.vendor, VendorPayment.amount, VendorPayment.paid_on, VendorPayment.method, VendorPayment.paying_account, VendorPayment.reference, VendorPayment.branch, VendorPayment.paid_by, VendorPayment.note) and `VendorPaymentAllocation` (data-model.md VendorPaymentAllocation.payment, VendorPaymentAllocation.invoice_line, VendorPaymentAllocation.amount) in vendors/models.py
- [ ] T122 [US5] Implement `create_vendor()`, `record_vendor_payment()`, `settle_vendor_refund()`, `vendor_balance()`, `vendor_ledger()`, `dues()` and `alert_vendor_dues()` in vendors/services.py (research R17; accounts checked with `finance.services.money_account_for()`)
- [ ] T123 [US5] Implement vendor directory (balance owed + pending refunds), create/edit with opening balance, vendor page (balance, dues, pending refunds, paginated ledger with running balance), vendor payment, refund settlement and all-vendor dues views in vendors/views.py, vendors/forms.py, vendors/urls.py and templates/vendors/*.html (contracts/routes.md Vendors)
- [ ] T124 [US5] Register the daily `alert_vendor_dues` task in vendors/tasks.py and core/celery.py

**Checkpoint**: US1–US5 work — quickstart.md Story 1–5 scenarios pass

---

## Phase 8: User Story 6 - Track expenses and see the profit (Priority: P1)

**Goal**: Simple accounting — record expenses (category, amount, paid-from money account, optional receipt and booking link), an expense report, and a profit & loss statement (sales − vendor costs − expenses) for any period and branch, with drill-down, print and CSV. No chart of accounts, journal, reconciliation, balance sheet, cash flow, fixed assets or period close.

**Independent Test**: spec.md US6 independent test (net profit ৳5,000); quickstart.md scenarios 6.1–6.16.

### Tests for User Story 6 (write first, must fail)

- [ ] T125 [P] [US6] Test expenses: required fields, `finance_expense_amount_positive`, `EXP-…` numbers per branch and year, inactive category or account refused, account allowed for the branch, linked line must be on a CONFIRMED invoice in the user's scope, soft delete and restore, audit entries for create/edit/delete/restore, in finance/tests/test_expenses.py
- [ ] T126 [P] [US6] Test `possible_duplicate_expenses()` and the `expense-duplicate-check` JSON (same date, amount, category and payee, payee case-insensitive, deleted expenses ignored, warning never blocks saving) in finance/tests/test_duplicates.py
- [ ] T127 [P] [US6] Test `expense_report()` with the Story 6 numbers (total ৳7,500; Office rent ৳6,000 = 80%, Internet & phone ৳1,500 = 20%), change against the comparison range (previous calendar month for a whole month — 1–30 Nov vs 1–31 Oct, 1–31 Mar vs Feb incl. leap year — otherwise the same number of days before), 12-month `TruncMonth` totals, every filter and the data-level scope, in finance/tests/test_expense_report.py (runs on SQLite and PostgreSQL)
- [ ] T128 [P] [US6] Test `profit_and_loss()` with the Story 6 independent test (sales ৳89,500, vendor costs ৳77,000, gross profit ৳12,500, expenses ৳7,500, net profit ৳5,000), the US4-7 refund (sales +৳10,000, vendor costs +৳7,000), a cancelled invoice (only its cancellation charge, on the cancellation date), a refund and a reissue in a later month, VAT excluded and shown as a note, the vendor-cost-missing warning, a negative result labelled "Net loss" with a positive amount on screen and the signed figure in the CSV (quickstart 6.15), the comparison column (same rule as T127, via `comparison_range()`, including a custom 10–19 range compared with the 10 days before it — quickstart 6.16), a refund on a part-paid line reducing sales by line total − refund charge (not by the customer refund), and branch statements adding up to the all-branches one, in finance/tests/test_profit_loss.py
- [ ] T129 [P] [US6] Test `sales_figures()` against the research R23 source table, `sales_figure_rows()` (drill-down rows add up to each figure) and `line_for_expense()` (scope, CONFIRMED only, `LINE_NOT_LINKABLE`) in sales/tests/test_sales_figures.py
- [ ] T130 [P] [US6] Test line profit minus linked expenses (US6-4: visa line ৳3,000 → ৳2,500 after a ৳500 courier expense; P&L counts it once, under Expenses) in sales/tests/test_line_profit_expenses.py
- [ ] T131 [P] [US6] Test finance views: `finance.view_profit_loss` and expense permissions, Sales Executive sees no Accounts menu and gets 404/403, data-level scope, receipt upload validation and private serving (`Cache-Control: no-store`), CSV (UTF-8 BOM, filters in the first rows) and print views, `invoice-line-search` JSON, the expense form at 375 px and without JS, and 404 for `/accounts/journals/` and `/accounts/chart/`, in finance/tests/test_views.py

### Implementation for User Story 6

- [ ] T132 [P] [US6] Implement `ExpenseCategory` (data-model.md ExpenseCategory.name, ExpenseCategory.is_active, ExpenseCategory.sort_order) and `Expense` (data-model.md Expense.number, Expense.spent_on, Expense.category, Expense.amount, Expense.paid_from, Expense.payee, Expense.note, Expense.receipt, Expense.invoice_line, Expense.branch, Expense.owner) with the named constraints and the two indexes in finance/models.py with migration; move the PDF/JPEG/PNG + 10 MB upload validator from customers/validators.py into core/validators.py and use it for receipts (stored under `media/receipts/`)
- [ ] T133 [US6] Implement `sales_figures()`, `sales_figure_rows()` and `line_for_expense()` in sales/services.py (research R23 source table; contracts/services.md sales.services)
- [ ] T134 [US6] Implement `record_expense()`, `possible_duplicate_expenses()`, `update_expense()`, `delete_expense()`, `restore_expense()` and `linked_expense_total()` in finance/services.py, and subtract `linked_expense_total()` in the `InvoiceLine.objects.with_amounts()` profit annotation in sales/models.py (FR-059)
- [ ] T135 [US6] Implement `comparison_range()`, `expense_report()`, `profit_and_loss()` (Net profit / Net loss label), `profit_and_loss_rows()` and `to_csv()` (signed figures) in finance/reports.py, exposed through finance/services.py (research R23)
- [ ] T136 [US6] Implement expense list (filters, search, filtered total), new ("Save and add another"), detail, edit, delete, restore and receipt views in finance/views.py, finance/forms.py, finance/urls.py with templates/finance/expense_list.html, expense_form.html and expense_detail.html (contracts/routes.md Accounts)
- [ ] T137 [US6] Implement `expense-duplicate-check` and `invoice-line-search` JSON views in finance/views_api.py and static/js/modules/expense.js (duplicate warning, invoice-line picker), on top of a plain form that works without JS (contracts/ajax.md Accounts)
- [ ] T138 [US6] Implement the expense report and profit & loss pages (period and branch filters, comparison column, vendor-cost-missing warning, drill-down page, CSV download) in finance/views_reports.py with templates/finance/expense_report.html, profit_loss.html, profit_loss_rows.html and print layouts templates/finance/print/expense_report.html and profit_loss.html (extend base.html, override `shell`, add static/css/pages/print.css, company header partial)
- [ ] T139 [P] [US6] Implement the expense-category settings screens (deactivate only once used) in finance/views_settings.py with templates/finance/settings/category_*.html; add the Accounts menu (Expenses, Expense report, Profit & loss) to core/templatetags/menu.py; seed `finance.view_profit_loss` and the FINANCE module scope for Management/Owner and Accounts Officer in core/management/commands/seed_release1.py
- [ ] T140 [US6] Show linked expenses on the invoice line card (roles with `view_cost_price` only) and an "Add expense for this line" link that opens `/accounts/expenses/new/?line=<id>` in templates/sales/invoice_detail.html

**Checkpoint**: Release 1 complete — all quickstart.md Story 1–6 scenarios (6.1–6.16) pass

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Quality gates and checks that span all six stories

- [ ] T141 [P] Add query-count tests (`django_assert_max_num_queries`) for lead list, Conversations inbox list, one conversation page, `inbox-poll`, `conversation-poll`, customer profile, invoice list/detail, vendor page, expense list, expense report and profit & loss, fixing N+1 with `select_related`/`prefetch_related`, in core/tests/test_query_counts.py
- [ ] T142 [P] Add a one-year performance test for `profit_and_loss()` and `expense_report()` with ~36,000 invoice lines and ~6,000 expenses (each under 10 s, SC-007) in finance/tests/test_performance.py
- [ ] T143 [P] Check every Release-1 template at 375 px, keyboard-only (labels, focus order, modal focus trap) and with JavaScript off (all forms still work), and grep templates/ and static/ for inline `style="`, inline scripts or `on*=` handlers, ID selectors, `!important` and hex colours outside tokens.css; fix every hit (quickstart X.2, X.8, X.9)
- [ ] T144 [P] Add a log-scan test that runs the demo flows and asserts no passport/NID numbers appear in logs in core/tests/test_log_redaction.py (quickstart X.4)
- [ ] T145 [P] Write the backup script (daily `pg_dump` + `media/documents/` and `media/receipts/` archive, 30-day retention) and restore notes in scripts/backup.sh and docs/operations.md (research R21)
- [ ] T146 Run `python manage.py check --deploy` with production env values and fix every warning in core/settings.py (quickstart X.3)
- [ ] T147 Enforce coverage gates (≥ 80% overall; 100% branch for sales, vendors, finance) in pyproject.toml and confirm `black --check`, `flake8`, `mypy`, `makemigrations --check` pass and the full suite passes on both SQLite and PostgreSQL (quickstart Quality gates)
- [ ] T148 [P] Write README.md (setup, seed, run, test), bring docs/SEO.md up to date, and update .env.example with every variable added during implementation
- [ ] T149 Run every scenario in specs/001-travel-business-os/quickstart.md end to end on the docker-compose stack and record results in specs/001-travel-business-os/checklists/quickstart-run.md

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies
- **Foundational (Phase 2)**: depends on Setup — BLOCKS all user stories
- **US1 (Phase 3)**: depends on Foundational only
- **US2 (Phase 4)**: depends on Foundational; uses US1 settings screens only for configuration (rules can be seeded without them)
- **US3 (Phase 5)**: depends on Foundational; its bookings panel is completed by T113 in US4; T082 uses `reply_in_conversation()` (T154) and T159 needs the US2 inbox (T156), so run those after US2
- **US4 (Phase 6)**: depends on Foundational; T113 touches US2/US3 templates, so run it after those phases
- **US5 (Phase 7)**: depends on Foundational and on US4 (vendor ledger entries come from invoice lines, reissues and refunds; refund settlement needs `LineRefund`)
- **US6 (Phase 8)**: depends on Foundational (money accounts) and on US4 (sales and vendor-cost figures come from invoice lines, reissues and refunds); independent of US5, so US5 and US6 can run in parallel; T140 touches the US4 invoice detail template
- **Polish (Phase 9)**: depends on all six stories

### Story completion order

```text
Setup → Foundational → US1 ┐            ┌→ US5 ┐
                       US2 ├→ US4 ───┤      ├→ Polish
                       US3 ┘            └→ US6 ┘
```

### Within Each User Story

- Test tasks first; they MUST fail before implementation starts (Constitution IV)
- Models → services → views/JSON → templates/JS → wiring
- Money services (T099–T103, T122, T134) each run in one `transaction.atomic()` and write an audit entry; none posts to a journal (there is none)

### Parallel Opportunities

- Setup: T004, T005, T007, T009, T010, T011, T012
- Foundational tests T013–T021 all in parallel; then T023, T024, T036, T038, T040, T041 in parallel with the model chain
- After Foundational: US1, US2 and US3 can be built in parallel by different people (different apps), except T082 and T159, which wait for T154/T156
- Within US2: tests T055–T059 and T150–T152 in parallel
- Within US4: tests T085–T093 and T114 in parallel; models T094, T096, T097, T098 in parallel after T095
- Within US5: tests T116–T120 in parallel
- Within US6: tests T125–T131 in parallel; T132 and T139 in parallel
- Polish: T141–T145 and T148 in parallel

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

# After T095 (Invoice/InvoiceLine), build the other sales models together:
Task: "Implement LineReissue and LineRefund in sales/models.py"
Task: "Implement Payment, PaymentAllocation, CustomerRefundPayout in sales/models.py"
Task: "Implement per-type details forms in sales/line_details.py"
```

Note: T096 and T097 both edit sales/models.py — if run in parallel, split them into sales/models/
package modules (`changes.py`, `payments.py`) re-exported from `sales/models/__init__.py`.

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 Setup → Phase 2 Foundational
2. Phase 3 US1 → validate quickstart 1.1–1.8 → demo sign-in, roles, settings, audit

### Incremental Delivery (Release 1)

1. Foundation + US1 → staff, roles and settings live
2. + US2 → WhatsApp/Messenger leads flowing into the pipeline, every chat synced and answered from the Conversations inbox
3. + US3 → customer profiles, documents, alerts and greetings
4. + US4 → invoicing, payments, reissues, refunds (first revenue on the platform)
5. + US5 → vendor dues
6. + US6 → expenses, expense report and profit & loss → Release 1 complete; run Polish and the full quickstart

### Parallel Team Strategy

1. Everyone: Setup + Foundational
2. Then: Developer A → US1, Developer B → US2, Developer C → US3
3. Then: A + C → US4 (largest story), B → US5 once US4's models (T095–T097) exist, C → US6 once US4 is done

---

## Notes

- [P] = different files, no dependency on unfinished tasks
- Commit after each task with a conventional prefix (`test:`, `feat:`, `fix:`) per the constitution
- Stop at any checkpoint to validate the story on its own
- Quotation, POS and inventory features are out of scope and must not be created
- Chart of accounts, journals, trial balance, bank reconciliation, cash/bank balances, balance sheet, cash flow statement, fixed assets and period close are out of scope and must not be created
