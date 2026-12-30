#!/bin/sh
# Wipe the jolshiri TEST data and load the demo data again. Touches only jolshiri's own database,
# its own Redis DB, and its own media folders. Never run this once real members are using the site.
# Usage: sh /root/jolshiri/deploy/hetzner/reset_demo.sh yes [factor, default 10]
set -eu
[ "${1:-}" = "yes" ] || { echo "This deletes every jolshiri account, listing and payment. Run again with: yes"; exit 1; }
cd /root/jolshiri
export LC_ALL=C.UTF-8
val() { grep -E "^$1=" .env | head -1 | cut -d= -f2-; }
DB_NAME="$(val DB_NAME)"
case "$DB_NAME" in jolshiri_*) ;; *) echo "Unexpected database name: $DB_NAME"; exit 1;; esac
RDB="$(val REDIS_CACHE_URL | sed 's|.*/||')"
systemctl stop jolshiri-web jolshiri-housekeeping.timer
cd /tmp && sudo -u postgres dropdb --if-exists "$DB_NAME" && cd /root/jolshiri
sh deploy/hetzner/create_db.sh
[ -n "$RDB" ] && [ "$RDB" -ge 5 ] && redis-cli -n "$RDB" FLUSHDB >/dev/null
rm -rf /var/www/jolshiri/media/* /root/jolshiri/private_media/*
.venv/bin/python manage.py migrate --noinput -v0
.venv/bin/python manage.py fetch_demo_photos --review || echo "Photos could not be downloaded; using the illustrations."
.venv/bin/python manage.py seed_demo
.venv/bin/python manage.py seed_more --factor "${2:-10}"
.venv/bin/python manage.py housekeeping >/dev/null
.venv/bin/python manage.py collectstatic --noinput -v0
chown -R root:www-data /var/www/jolshiri
systemctl start jolshiri-web jolshiri-housekeeping.timer
sleep 3
systemctl is-active jolshiri-web jolshiri-housekeeping.timer
