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
systemctl restart jolshiri-web
sleep 3
systemctl is-active jolshiri-web jolshiri-housekeeping.timer
