#!/usr/bin/env bash
# Nightly backup: database dump plus uploaded files, kept for 30 days.
# Cron (as user jolshiri):  30 2 * * *  /srv/jolshiri/deploy/backup.sh
set -e
cd /srv/jolshiri
set -a; . ./.env; set +a
DEST=/srv/backups/jolshiri; mkdir -p "$DEST"
STAMP=$(date +%Y%m%d-%H%M)
PGPASSWORD="$DB_PASSWORD" pg_dump -h "${DB_HOST:-localhost}" -U "$DB_USER" -Fc "$DB_NAME" > "$DEST/db-$STAMP.dump"
tar -czf "$DEST/files-$STAMP.tgz" media private_media
find "$DEST" -type f -mtime +30 -delete
