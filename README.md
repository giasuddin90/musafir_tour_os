# Musafir Travel OS — Release 1

One platform for Musafir Tours: leads and the WhatsApp/Messenger inbox, customer 360, simple invoicing with
reissues and refunds, vendor dues, expenses and profit & loss — all under role- and data-level access control.

Stack: Python 3.12, Django 5.2, server-rendered Bootstrap 5.3 templates with small vanilla ES modules,
SQLite (development/tests) and PostgreSQL 16 (production), Celery + Redis for scheduled and background work.

## Run locally

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env            # set SECRET_KEY; CELERY_TASK_ALWAYS_EAGER=true runs jobs inline
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_release1 --demo   # roles, templates, categories + demo company
.venv/bin/python manage.py runserver
```

Sign in at http://localhost:8000/ with an account from `.env.demo` (written by the seed, not committed),
e.g. `owner@musafir.test` or `admin@musafir.test` (super admin).

## Demo data (manual only)

To fill reports, the dashboard and the P&L with a year of realistic business, run this once after
`seed_release1 --demo`:

```sh
.venv/bin/python manage.py seed_demo --months 12     # asks before writing; --no-input skips the question
```

It adds leads, invoices with partial payments, reissues and refunds, vendor costs and payments,
expenses, service cases and tasks, attendance, leave, payroll, investors and a loan. Everything goes
through the services, so document numbers, audit rows and money rules hold. It only **adds** rows and never
changes or deletes existing ones. It never runs automatically. It refuses when `DEBUG` is off (unless
`--allow-non-debug` is passed) or when real message providers are configured, and a second run does
nothing. With the same `--seed` (default 42), `--until` (default: end of last month) and `--months`, it
creates the same data each time.

## Try the WhatsApp / Messenger inbox without Meta

With `MESSAGING_PROVIDER=console` and `WA_MAIN_APP_SECRET` set in `.env`, simulate signed webhooks:

```sh
.venv/bin/python manage.py simulate_inbound whatsapp --from +8801711000001 --text "Umrah package for 2 in March"
.venv/bin/python manage.py simulate_inbound whatsapp --from +8801711000001 --image ./passport.jpg
.venv/bin/python manage.py simulate_inbound whatsapp --status read --message-id <id from the reply>
.venv/bin/python manage.py simulate_inbound messenger --from PSID123 --text "Hotel please"
```

## Tests and quality gates

```sh
PATH=.venv/bin:$PATH scripts/check_quality.sh
```

Runs black, flake8, mypy (django-stubs), the migrations check, the test suite with coverage (≥ 80% overall)
and 100% branch coverage on the money code (`sales` services/amounts/querysets, `vendors.services`,
`finance` services/reports). Run the suite on PostgreSQL too:

```sh
DB_NAME=musafir DB_USER=musafir DB_PASSWORD=musafir .venv/bin/pytest -o addopts="" --create-db
```

## Layout

`core/` (settings, shared base models, permissions/scope mixins, numbering, notifications) and one app per
domain: `users`, `company`, `audit`, `customers`, `crm`, `messaging`, `vendors`, `sales`, `finance`.
Templates in `templates/` (every page extends `base.html`), CSS/JS in `static/`, private uploads in `media/`.
Operations (jobs, backups, restore, channels): [`docs/operations.md`](docs/operations.md).
