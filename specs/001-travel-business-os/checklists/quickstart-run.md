# Quickstart run — Release 1 (2026-11-24)

**Environment**: macOS, Python 3.12.9 virtualenv, SQLite, console providers, Celery eager
(`CELERY_TASK_ALWAYS_EAGER=true`). Docker is not installed on this machine, so the docker-compose stack itself
(Gunicorn, Nginx, beat) has not been run.

**Follow-up run (2026-11-25)** on a temporary PostgreSQL 17 cluster (Homebrew; production target is 16) and a
temporary Redis:

- Full suite on PostgreSQL: **312 passed, 0 skipped** — includes the concurrent document-number test and the
  PostgreSQL audit trigger. Also passed with the Django cache on Redis.
- Bug found and fixed: row locks combined with `select_related` on nullable foreign keys failed on PostgreSQL
  ("FOR UPDATE cannot be applied to the nullable side of an outer join"); all locks now use `of=("self",)`.
- Real asynchronous path: a signed WhatsApp webhook was processed by a Celery worker over Redis into
  PostgreSQL. On macOS the prefork pool crashes (known Celery limitation) — use `--pool=solo` locally.
- Gap found and fixed: a webhook event whose task was lost stayed PENDING. Tasks now use late acks
  (redelivered if a worker dies) and a 5-minute beat job `requeue_stuck_inbound_events` re-queues events still
  PENDING after 2 minutes; verified end to end.

## How each scenario was checked

Most scenarios are covered by automated tests that use the spec's own figures; a smaller set was also run by hand
on a fresh `migrate` + `seed_release1 --demo` database through the browser.

| Scenarios | Result | Evidence |
|---|---|---|
| 1.1–1.8 Company setup and access | Pass (automated) | `users/tests/test_auth.py`, `test_admin_flows.py`, `test_settings_views.py`, `company/tests/test_views.py`, `audit/tests/*`, `core/tests/test_menu.py` |
| 2.1–2.11 Leads | Pass (automated) | `crm/tests/*`, `messaging/tests/test_webhooks.py` |
| 2.1, 2.12–2.14 Inbox by hand | Pass (manual) | `simulate_inbound` text + PDF → lead assigned to exec1 by round robin, conversation unread in exec1's inbox, reply sent from the conversation page shows "Sent" with the author |
| 2.12–2.21 Inbox | Pass (automated) | `messaging/tests/test_conversations.py`, `test_reply.py`, `test_inbox_views.py`, `test_save_attachment.py` |
| 3.1–3.9 Customer 360 | Pass (automated) | `customers/tests/*`, `sales/tests/test_customer_ledger.py::test_us3_2_profile_balance` |
| 4.1–4.18 Invoices, refunds, reissues | Pass (automated) | `sales/tests/*` (worked example ৳83,000 / ৳89,500 / ৳70,000 refund), `customers/tests/test_repeat.py` |
| 5.1–5.9 Vendor dues | Pass (automated) | `vendors/tests/*` (US5 independent test ৳27,000, invariants) |
| 6.1–6.16 Expenses and P&L | Pass (automated) | `finance/tests/*` (net profit ৳5,000, expense report ৳7,500 80/20, Net loss CSV, 10–19 comparison) |
| X.1 English, ৳ format | Pass | `core/tests/test_money.py`; manual pages |
| X.2 375 px | Pass (manual, key pages) | No horizontal scroll at 375 px on dashboard, inbox, conversation, leads, board, new lead, customers, invoices, new invoice |
| X.3 `check --deploy` | Pass | `DEBUG=false … manage.py check --deploy` → no issues |
| X.4 No identity numbers in logs | Pass (automated) | `core/tests/test_log_redaction.py` |
| X.5 Speed | Pass (automated, SQLite) | `core/tests/test_query_counts.py` (no N+1); `finance/tests/test_performance.py` one-year P&L and expense report ≈ 3.5 s incl. data load |
| X.6, X.10 Timing with trained users | Not run | Needs real users |
| X.7 noindex / robots | Pass (automated) | `core/tests/test_core_views.py` |
| X.8 No inline styles/scripts, no `!important`/ID selectors/stray hex | Pass (automated) | `core/tests/test_frontend_rules.py` |
| X.9 Works without JavaScript | Pass (automated) | plain-form tests in `crm/tests/test_views.py`, `messaging/tests/test_inbox_views.py`, `sales/tests/test_views.py`, `finance/tests/test_views.py` |

## Found and fixed during the run

- Desktop sidebar lost its dark background (Bootstrap `offcanvas-lg` forces a transparent background at ≥ 992 px) → background moved to a wrapper.
- Reply and internal-note boxes on the conversation page shared the same field id → the note form now has its own prefix.
- `inbox-poll` loaded each conversation owner separately (N+1) → owners are loaded in one query.

## Quality gates

`scripts/check_quality.sh`: black, flake8, mypy (django-stubs), `makemigrations --check`, 274 tests passed
(1 PostgreSQL-only test skipped on SQLite), coverage 84.6% overall, 100% branch on money code.
