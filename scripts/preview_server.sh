#!/usr/bin/env bash
# Throwaway preview server for visual checks: its own SQLite database full of demo data,
# so pages can be opened and clicked without touching the real development database.
#
#   scripts/preview_server.sh [port]          # default port 8010; builds the database once
#   FRESH=1 scripts/preview_server.sh [port]  # throw the old preview database away first
#   FRESH=1 MONTHS=6 scripts/preview_server.sh  # more demo business (default 3 months)
#
# Everything lives in .claude/state/preview/ (git-ignored): preview.sqlite3 and passwords.env,
# the demo sign-ins (e.g. owner@musafir.test). Uploaded files still go to media/.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${1:-8010}"
DIR="$PWD/.claude/state/preview"
PY=".venv/bin/python"

# These win over .env (load_dotenv never overrides a variable that is already set).
export DB_NAME=""
export DB_SQLITE_PATH="$DIR/preview.sqlite3"
export DEBUG=true
export CELERY_TASK_ALWAYS_EAGER=true
export MESSAGING_PROVIDER=console
export SMS_PROVIDER=console
export EMAIL_HOST=""

# Safety net: stop unless Django really points at the preview file.
"$PY" -c '
import os, sys, django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()
from django.conf import settings
engine, name = settings.DATABASES["default"]["ENGINE"], str(settings.DATABASES["default"]["NAME"])
if engine != "django.db.backends.sqlite3" or name != os.environ["DB_SQLITE_PATH"]:
    sys.exit(f"Refusing to run: the database is {engine} {name}, not the preview file.")
'

if [ "${FRESH:-}" = "1" ]; then
  rm -f "$DIR/preview.sqlite3" "$DIR/passwords.env"
fi

if [ ! -f "$DIR/preview.sqlite3" ]; then
  mkdir -p "$DIR"
  echo "Building the preview database in $DIR (about 10 seconds)..."
  "$PY" manage.py migrate --no-input -v 0
  "$PY" manage.py seed_release1 --demo --passwords-file "$DIR/passwords.env"
  "$PY" manage.py seed_demo --months "${MONTHS:-3}" --no-input
fi

echo "Preview: http://127.0.0.1:$PORT  (sign-ins in $DIR/passwords.env)"
exec "$PY" manage.py runserver "127.0.0.1:$PORT"
