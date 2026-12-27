#!/usr/bin/env bash
# Jolshiri Abashon — one command to set up and start the whole platform on macOS (or Linux).
#
#   bash run.sh            set up (first time only) and start
#   bash run.sh --reset    wipe the local database and demo files, then start fresh
#   PORT=9000 bash run.sh  use another port
#
set -e
cd "$(dirname "$0")"
GREEN=$'\033[32m'; BOLD=$'\033[1m'; DIM=$'\033[2m'; RESET=$'\033[0m'
say() { echo "${GREEN}▸${RESET} $*"; }

if [ "$1" = "--reset" ]; then
  say "Removing the local database and uploaded demo files"
  rm -rf db.sqlite3 media private_media
fi

# ---------------------------------------------------------------- 1. find Python 3.10 or newer
py_ok() { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; }
PY=""
for c in "${PYTHON:-}" python3.13 python3.12 python3.11 python3.10 \
         /opt/homebrew/bin/python3 /usr/local/bin/python3 \
         /Library/Frameworks/Python.framework/Versions/3.1[0-9]/bin/python3 python3; do
  [ -n "$c" ] && command -v "$c" >/dev/null 2>&1 && py_ok "$c" && { PY="$(command -v "$c")"; break; }
done

USE_UV=""
if [ -z "$PY" ]; then
  # The Python that comes with macOS is 3.9, too old for Django 5. uv fetches a private copy of
  # Python 3.12 into your home folder; nothing system-wide is changed.
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  if ! command -v uv >/dev/null 2>&1; then
    say "Python 3.10+ not found. Installing uv (a small Python manager) into ~/.local/bin"
    curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  fi
  command -v uv >/dev/null 2>&1 || { echo "Could not install uv. Install Python 3.12 from https://www.python.org/downloads/ and run again."; exit 1; }
  USE_UV=1
fi

# ---------------------------------------------------------------- 2. virtual environment
if [ -x .venv/bin/python ] && ! py_ok .venv/bin/python; then rm -rf .venv; fi
if [ ! -x .venv/bin/python ]; then
  say "Creating a virtual environment"
  if [ -n "$USE_UV" ]; then uv venv --python 3.12 .venv >/dev/null; else "$PY" -m venv .venv; fi
fi
VPY=.venv/bin/python
STAMP=.venv/.requirements.sha
WANT=$(cat requirements.txt | shasum 2>/dev/null | cut -d' ' -f1 || cat requirements.txt | sha1sum | cut -d' ' -f1)
if [ ! -f "$STAMP" ] || [ "$(cat "$STAMP")" != "$WANT" ]; then
  say "Installing packages (first run takes a minute)"
  if [ -n "$USE_UV" ]; then
    uv pip install --python "$VPY" -q -r requirements.txt
  else
    "$VPY" -m pip install -q --upgrade pip
    "$VPY" -m pip install -q -r requirements.txt
  fi
  echo "$WANT" > "$STAMP"
fi

# ---------------------------------------------------------------- 3. database and demo data
[ -f .env ] || cp .env.example .env
say "Preparing the database"
"$VPY" manage.py migrate --noinput -v 0
"$VPY" manage.py seed_demo | grep -E "created|ready|written" | sed "s/^/  ${DIM}/;s/$/${RESET}/" || true
"$VPY" manage.py housekeeping >/dev/null 2>&1 || true

# ---------------------------------------------------------------- 4. start
PORT=${PORT:-8000}
PORT=$("$VPY" - "$PORT" <<'EOF'
import socket, sys
p = int(sys.argv[1])
for port in range(p, p + 20):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port)); print(port); break
    except OSError:
        continue
    finally:
        s.close()
EOF
)
URL="http://127.0.0.1:$PORT"
cat <<EOF

  ${BOLD}Jolshiri Abashon is running:${RESET}  $URL      (press Ctrl+C to stop)

  ${BOLD}Login${RESET}                                         ${BOLD}Password${RESET}       ${BOLD}Opens${RESET}
  admin@jolshiri.local      (everything)          Admin@12345    $URL/ops/
  finance@jolshiri.local    (finance desk)        Finance@12345  $URL/finance/
  support@jolshiri.local    (support, content)    Support@12345  $URL/ops/
  officer@jolshiri.local    (verification)        Officer@12345  $URL/verification/staff/
  gate@jolshiri.local       (gate desk)           Gate@12345     $URL/gate/desk/
  owner@demo.local  visitor@demo.local  developer@demo.local  service@demo.local   Demo@12345

  Bangla: press "বাংলা" at the top of any page.   Django admin: $URL/django-admin/

EOF
( sleep 2; command -v open >/dev/null 2>&1 && open "$URL" >/dev/null 2>&1 ) &
exec "$VPY" manage.py runserver "127.0.0.1:$PORT"
