# Musafir Travel OS — Release 1

One platform for Musafir Tours: leads and the WhatsApp/Messenger inbox, customer 360, simple invoicing with
reissues and refunds, vendor dues, expenses and profit & loss — all under role- and data-level access control.

Stack: Python 3.12, Django 5.2, server-rendered Bootstrap 5.3 templates with small vanilla ES modules,
SQLite (development/tests) and PostgreSQL 16 (production), Celery + Redis for scheduled and background work.
Specification and design: [`specs/001-travel-business-os/`](specs/001-travel-business-os/).

## Run locally (no Docker)

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements/development.txt
cp .env.example .env            # set SECRET_KEY; CELERY_TASK_ALWAYS_EAGER=true runs jobs inline
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_release1 --demo   # roles, templates, categories + demo company
.venv/bin/python manage.py runserver
```

Sign in at http://localhost:8000/ with an account from `.env.demo` (written by the seed, not committed),
e.g. `owner@musafir.test` or `admin@musafir.test` (super admin).

## Run with Docker

```sh
cp .env.example .env
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_release1 --demo
```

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
DATABASE_URL=postgres://musafir:musafir@localhost:5432/musafir .venv/bin/pytest -o addopts="" --create-db
```

## Layout

`core/` (settings, shared base models, permissions/scope mixins, numbering, notifications) and one app per
domain: `users`, `company`, `audit`, `customers`, `crm`, `messaging`, `vendors`, `sales`, `finance`.
Templates in `templates/` (every page extends `base.html`), CSS/JS in `static/`, private uploads in `media/`.
Operations (jobs, backups, restore, channels): [`docs/operations.md`](docs/operations.md).
