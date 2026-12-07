# Operations — Musafir Travel OS (Release 1)

## Services (docker-compose)

| Service | Purpose |
|---|---|
| `web` | Django on Gunicorn (`core.wsgi`) |
| `worker` | Celery worker: outbound messages, webhook processing, media downloads |
| `beat` | Celery beat: SLA reassignment, follow-up reminders, overdue alerts, passport alerts, greetings, vendor dues, offline attendance devices |
| `db` | PostgreSQL 16 |
| `redis` | Redis 7 (Celery broker and Django cache: sign-in lockout, presence, settings cache) |
| `nginx` | Serves `/static/` only; `/media/` is never served (private files go through permission-checked views). Proxies `/iclock/` on plain HTTP for fingerprint devices ([biometric-f22.md](biometric-f22.md)) |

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
| `hr.tasks.alert_silent_devices` (attendance devices silent for 30 minutes; skips weekly days off) | hourly 10:00–18:00 |

All jobs only notify staff (and send consenting birthday/anniversary greetings); there are no automatic
customer reminders.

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

### Automatic deploy (GitHub Actions)

`.github/workflows/deploy.yml` runs on every push to `main` (or by hand from the Actions tab). It connects
to the server as `root` over SSH and, in the checkout at `DEPLOY_PATH`, runs `git pull --ff-only origin main`,
`.venv/bin/pip install -r requirements.txt`, `manage.py migrate --noinput` and `manage.py collectstatic
--noinput`, then `DEPLOY_RESTART_CMD` if it is set. Only one deploy runs at a time.

Set these in GitHub → Settings → Secrets and variables → Actions:

| Name | Kind | Value |
|---|---|---|
| `DEPLOY_SSH_KEY` | secret | Private key of a deploy key pair; its public key goes in `/root/.ssh/authorized_keys` |
| `DEPLOY_KNOWN_HOSTS` | secret | Output of `ssh-keyscan -t ed25519 159.223.55.90`, checked against the server's real host key |
| `DEPLOY_HOST` | variable | Server address (default `159.223.55.90`) |
| `DEPLOY_PATH` | variable | The repo checkout on the server (default `/root/musafir_tour_os`) |
| `DEPLOY_RESTART_CMD` | variable | Command that reloads the app, e.g. `systemctl restart gunicorn celery` |

The server checkout needs a `.venv`, a production `.env`, and read access to this GitHub repository (a
read-only deploy key on the server), so `git pull` works without a password.

## Passwords

There is no self-service reset. The super admin resets staff passwords in Settings → Staff. If the super
admin's own password is lost, the operator runs `docker compose exec web python manage.py changepassword <email>`.

## WhatsApp / Messenger

Each channel account (Settings → Channels) has an env prefix such as `WA_MAIN`. Set
`<PREFIX>_ACCESS_TOKEN`, `<PREFIX>_APP_SECRET` and `<PREFIX>_VERIFY_TOKEN` in `.env`, set
`MESSAGING_PROVIDER=meta`, and register the webhook URL `https://<host>/webhooks/whatsapp/<account id>/`
(or `/webhooks/messenger/<account id>/`) with the verify token in the Meta app dashboard.

## Fingerprint attendance devices

ZKTeco F22 terminals push punches to `/iclock/` (ADMS). Device, server (Nginx on plain HTTP) and HR
setup, troubleshooting and security notes: [biometric-f22.md](biometric-f22.md).
