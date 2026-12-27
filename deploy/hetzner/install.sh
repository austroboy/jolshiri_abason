#!/bin/sh
# First install of jolshiri on the shared server. Touches only jolshiri things. Safe to run again.
# Usage: sh /root/jolshiri/deploy/hetzner/install.sh <domain>
set -eu
DOMAIN="${1:?give the domain}"
export LC_ALL=C.UTF-8
cd /root/jolshiri
UV=/root/.local/bin/uv

echo "== 1. Python packages (own .venv, Python 3.12)"
[ -x .venv/bin/python ] || $UV venv -q --python 3.12 .venv
$UV pip install -q --python .venv/bin/python -r requirements-prod.txt

echo "== 2. Pick a free Redis DB (empty and not named in any other project's settings)"
if [ -f .env ]; then
  echo ".env already exists: kept as it is"
else
  USED="$(grep -rhoE '6379/[0-9]+' /root/*/.env /root/*/*/.env /etc/systemd/system/*.service 2>/dev/null | cut -d/ -f2 | sort -u | tr '\n' ' ')"
  echo "Redis DBs named by other projects: ${USED:-none}"
  RDB=""
  for n in 15 14 13 12 11 10 9 8 7 6 5; do
    case " $USED " in *" $n "*) continue;; esac
    [ "$(redis-cli -n $n DBSIZE)" = "0" ] && { RDB=$n; break; }
  done
  [ -n "$RDB" ] || { echo "No free Redis DB found. Stopping."; exit 1; }
  sh deploy/hetzner/make_env.sh "$DOMAIN" "$RDB"
fi

echo "== 3. Database (role jolshiri_user, database jolshiri_db)"
sh deploy/hetzner/create_db.sh

echo "== 4. Folders"
mkdir -p /var/www/jolshiri/static /var/www/jolshiri/media /var/www/jolshiri/acme /var/log/jolshiri /root/jolshiri/private_media
chown -R root:www-data /var/www/jolshiri
chmod -R 750 /var/www/jolshiri
chmod 700 /root/jolshiri/private_media

echo "== 5. Tables, base data, static files"
.venv/bin/python manage.py migrate --noinput -v0
.venv/bin/python manage.py setup_live
.venv/bin/python manage.py collectstatic --noinput -v0
.venv/bin/python manage.py check --deploy --fail-level ERROR 2>&1 | tail -1

echo "== 6. Services (jolshiri-web, jolshiri-housekeeping.timer)"
cp deploy/hetzner/jolshiri-web.service deploy/hetzner/jolshiri-housekeeping.service deploy/hetzner/jolshiri-housekeeping.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable -q jolshiri-web jolshiri-housekeeping.timer
systemctl restart jolshiri-web
systemctl start jolshiri-housekeeping.timer
sleep 4
systemctl is-active jolshiri-web jolshiri-housekeeping.timer

echo "== 7. Socket test (expect 200)"
curl -s -o /dev/null -w "%{http_code}\n" --unix-socket /run/jolshiri/gunicorn.sock -H "Host: $DOMAIN" -H "X-Forwarded-Proto: https" http://localhost/
cp deploy/hetzner/logrotate.conf /etc/logrotate.d/jolshiri
echo "Done. nginx is not changed yet."
