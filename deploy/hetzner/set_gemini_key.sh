#!/bin/sh
# Ask for the Gemini API key in the terminal (it is not shown while typing), save it in /root/jolshiri/.env,
# test it, and restart only jolshiri-web.  Usage:  ssh -t hetzner 'sh /root/jolshiri/deploy/hetzner/set_gemini_key.sh'
# More capacity: give several keys from DIFFERENT Google Cloud projects, separated by commas.
set -eu
cd /root/jolshiri
printf "Paste your Gemini API key (or several, comma separated), then press Enter: "
stty -echo 2>/dev/null || true
read -r KEY
stty echo 2>/dev/null || true
echo
KEY="$(printf %s "$KEY" | tr -d ' \r\n')"
[ -n "$KEY" ] || { echo "No key given. Nothing changed."; exit 1; }
case "$KEY" in *[!A-Za-z0-9_.,-]*) echo "That does not look like a Gemini key. Nothing changed."; exit 1;; esac
cp .env .env.bak-gemini && chmod 600 .env.bak-gemini
grep -v '^GEMINI_API_KEYS=' .env > .env.tmp || true
printf 'GEMINI_API_KEYS=%s\n' "$KEY" >> .env.tmp
grep -q '^GEMINI_MODELS=' .env.tmp || printf 'GEMINI_MODELS=gemini-3.5-flash-lite,gemini-3.1-flash-lite\n' >> .env.tmp
mv .env.tmp .env && chmod 600 .env
rm -f .env.bak-gemini
export LC_ALL=C.UTF-8
.venv/bin/python manage.py assistant_check
systemctl restart jolshiri-web
sleep 3
systemctl is-active jolshiri-web
echo "Saved. Jolshiri One now uses Gemini."
