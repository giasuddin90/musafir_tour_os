# Operations — Musafir Travel OS (Release 1)

## Services (docker-compose)

| Service | Purpose |
|---|---|
| `web` | Django on Gunicorn (`core.wsgi`) |
| `worker` | Celery worker: outbound messages, webhook processing, media downloads |
| `beat` | Celery beat: SLA reassignment, follow-up reminders, overdue alerts, passport alerts, greetings, vendor dues |
| `db` | PostgreSQL 16 |
| `redis` | Redis 7 (Celery broker and Django cache: sign-in lockout, presence, settings cache) |
| `nginx` | Serves `/static/` only; `/media/` is never served (private files go through permission-checked views) |

Health: `GET /healthz` → `{"db": "ok", "redis": "ok"}` (200) or 503.

## Scheduled jobs (Asia/Dhaka)

| Job | When |
|---|---|
| `crm.tasks.reassign_unanswered_leads`, `send_follow_up_reminders`, `notify_overdue_follow_ups` | every 5 minutes |
| `messaging.tasks.requeue_stuck_inbound_events` (webhook events still PENDING after 2 minutes) | every 5 minutes |
| `sales.tasks.notify_overdue_invoices` | daily 07:30 |
| `customers.tasks.passport_expiry_alerts` | daily 08:00 |
| `vendors.tasks.alert_vendor_dues` | daily 08:15 |
| `messaging.tasks.send_occasion_greetings` | daily 09:00 |
| `operations.tasks.escalate_overdue_tasks` | every 15 minutes |
| `operations.tasks.alert_ticket_time_limits` | hourly at :05 |
| `investments.tasks.alert_loan_dues` | daily 08:30 |

A job whose page is switched off in `features.json` (see "Release switches" below) runs but does
nothing until the page is on again. `requeue_stuck_inbound_events` always runs.

All jobs only notify staff (and send consenting birthday/anniversary greetings); there are no automatic
customer reminders.

## Release switches

`features.json` (project root, committed) says which sidebar pages are live. `FEATURES_FILE` names
it; an empty value turns every page on. A page that is off is hidden from the sidebar, the
dashboard and the reports, its URLs answer 404, and its scheduled jobs do nothing. The file is
re-read when it changes, so no restart is needed. Run `manage.py check` after editing it: it
reports a missing, unknown or non-true/false entry.

## Backups and restore (SC-008)

`scripts/backup.sh` runs daily from cron on the host and keeps 30 days in `$BACKUP_DIR`:

- `db_<stamp>.dump` — `pg_dump --format=custom` of the `musafir` database
- `media_<stamp>.tar.gz` — the whole private `media/` folder (documents, chat media, receipts)

Copy the backup folder off the server (another region or provider) every day.

### Restore (test it at least once a quarter)

```sh
docker compose stop web worker beat
docker compose exec -T db dropdb -U musafir musafir
docker compose exec -T db createdb -U musafir musafir
docker compose exec -T db pg_restore -U musafir -d musafir --no-owner < /var/backups/musafir/db_<stamp>.dump
docker compose exec -T web sh -c 'rm -rf /app/media/*'
docker compose exec -T web tar -xzf - -C /app < /var/backups/musafir/media_<stamp>.tar.gz
docker compose start web worker beat
```

Then sign in, open a customer with documents, an invoice and the profit & loss to confirm the restore.
The audit-trail trigger is part of the schema, so it is restored with the dump.

Tasks are acknowledged late and redelivered if a worker dies; every task is safe to repeat. On macOS
(local development) run the worker with `celery -A core worker --pool=solo`; the prefork pool is for Linux.

## Releases

1. `scripts/check_quality.sh` (black, flake8, mypy, migrations check, tests on SQLite + PostgreSQL, coverage gates).
2. `python manage.py check --deploy` with the production environment.
3. `docker compose build && docker compose run --rm web python manage.py migrate && docker compose up -d`.

## Demo data

`manage.py seed_demo` adds months of made-up business data for demos. It is **not** a scheduled
job and nothing calls it: not migrations, signals, Celery beat or other seed commands. Never run it on
the production database. It refuses when `DEBUG` is off unless `--allow-non-debug` is passed, so use
that flag only on a staging or demo server. It only adds rows and runs in one transaction. The demo
customers use `@demo.musafir.test` addresses.

## Passwords

There is no self-service reset. The super admin resets staff passwords in Settings → Staff. If the super
admin's own password is lost, the operator runs `docker compose exec web python manage.py changepassword <email>`.

## WhatsApp / Messenger

Each channel account (Settings → Channels) has an env prefix such as `WA_MAIN`. Set
`<PREFIX>_ACCESS_TOKEN`, `<PREFIX>_APP_SECRET` and `<PREFIX>_VERIFY_TOKEN` in `.env`, set
`MESSAGING_PROVIDER=meta`, and register the webhook URL `https://<host>/webhooks/whatsapp/<account id>/`
(or `/webhooks/messenger/<account id>/`) with the verify token in the Meta app dashboard.
