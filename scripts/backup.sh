#!/usr/bin/env sh
# Daily backup (research R21, SC-008): PostgreSQL dump + private uploaded files, kept for 30 days.
# Run from cron on the host, e.g.  15 2 * * *  /srv/musafir/scripts/backup.sh
# Needs: docker compose stack running; BACKUP_DIR writable (default /var/backups/musafir).
set -eu
BACKUP_DIR="${BACKUP_DIR:-/var/backups/musafir}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
STAMP="$(date +%Y-%m-%d_%H%M)"
COMPOSE="${COMPOSE:-docker compose}"

mkdir -p "$BACKUP_DIR"
umask 077

# 1. Database (custom format: restorable table by table with pg_restore)
$COMPOSE exec -T db pg_dump -U musafir -d musafir --format=custom --no-owner \
  > "$BACKUP_DIR/db_$STAMP.dump"

# 2. Uploaded files: customer documents, chat media and expense receipts (media/ is private)
$COMPOSE exec -T web tar -czf - -C /app media \
  > "$BACKUP_DIR/media_$STAMP.tar.gz"

# 3. Keep 30 days
find "$BACKUP_DIR" -type f \( -name 'db_*.dump' -o -name 'media_*.tar.gz' \) -mtime +"$RETENTION_DAYS" -delete

echo "Backup written to $BACKUP_DIR (db_$STAMP.dump, media_$STAMP.tar.gz)"
