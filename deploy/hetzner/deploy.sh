#!/bin/sh
# Update jolshiri on the shared server. Restarts ONLY jolshiri-web.
set -eu
cd /root/jolshiri
export LC_ALL=C.UTF-8
git pull --ff-only
/root/.local/bin/uv pip install --python .venv/bin/python -q -r requirements-prod.txt
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py setup_live >/dev/null
.venv/bin/python manage.py collectstatic --noinput -v0
# our own units only: copy them if they changed
for u in jolshiri-web.service jolshiri-housekeeping.service jolshiri-housekeeping.timer; do
  cmp -s deploy/hetzner/$u /etc/systemd/system/$u || { cp deploy/hetzner/$u /etc/systemd/system/$u; RELOAD=1; }
done
[ -z "${RELOAD:-}" ] || systemctl daemon-reload
systemctl restart jolshiri-web
sleep 3
systemctl is-active jolshiri-web jolshiri-housekeeping.timer
