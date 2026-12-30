# jolshiri on the shared Hetzner server

These files follow `SHARED_SERVER_DEPLOY.md`. The other projects on the server (talentek.bd, HRM,
SaloonTracker, sfpro and any others) are never touched: every name, path, service, database, Redis DB,
cookie and cache prefix below carries `jolshiri`.

| Item | Value |
|---|---|
| APP | `jolshiri` (confirm with the discovery output that nothing else uses it) |
| Code | `/root/jolshiri` (git clone of `austroboy/jolshiri_abason`) |
| Env file | `/root/jolshiri/.env` (chmod 600, written on the server by `make_env.sh`) |
| Static / media | `/var/www/jolshiri/static`, `/var/www/jolshiri/media` |
| Private files | `/root/jolshiri/private_media` (ID papers, chat files; never served by nginx) |
| Socket | `/run/jolshiri/gunicorn.sock` |
| Logs | `/var/log/jolshiri/`, `journalctl -u jolshiri-web` |
| Domain | `jolshiriabasons.site` (DNS at Spaceship, not Cloudflare) |
| TLS | Let's Encrypt via `certbot certonly --webroot` (never `certbot --nginx`), files in `/etc/letsencrypt/live/jolshiriabasons.site/` |
| nginx | `/etc/nginx/sites-available/jolshiri.conf` + symlink |
| systemd | `jolshiri-web.service`, `jolshiri-housekeeping.service` + `.timer` |
| Postgres | `jolshiri_db`, role `jolshiri_user` (LOGIN, NOSUPERUSER) |
| Redis | one free DB number of 5 or higher, cache only, key prefix `jolshiri` |
| Workers | gunicorn 2 workers x 2 threads |

No Celery: the scheduled jobs (renewals, expiries, payouts, bank deductions, accounting) run with
`manage.py housekeeping` from the `jolshiri-housekeeping.timer` every 15 minutes (hard rule 12 allows
a systemd timer named after the project). So there is no worker, beat or Celery queue, and only one
Redis DB is needed.

## First install

1. DNS (Spaceship): `A` records `@` and `www` to `167.233.74.176`.
2. Deploy key `/root/.ssh/github_jolshiri` + SSH alias `github-jolshiri` (read-only key added in GitHub).
3. Clone: `GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=accept-new" git clone git@github-jolshiri:austroboy/jolshiri_abason.git /root/jolshiri`
4. Install: `sh /root/jolshiri/deploy/hetzner/install.sh jolshiriabasons.site`
   (own .venv, a Redis DB that is empty and not named by any other project, `.env` with secrets made on
   the server, own Postgres role and DB, folders, migrate, `setup_live`, collectstatic, services, socket test).
5. nginx stage 1 (HTTP, for the certificate):
   `sed "s/DOMAIN/jolshiriabasons.site/g" /root/jolshiri/deploy/hetzner/nginx-stage1.conf > /etc/nginx/sites-available/jolshiri.conf && ln -sf /etc/nginx/sites-available/jolshiri.conf /etc/nginx/sites-enabled/jolshiri.conf && nginx -t && systemctl reload nginx`
   If `nginx -t` fails: `rm /etc/nginx/sites-enabled/jolshiri.conf` and do not reload.
6. Certificate: `certbot certonly --webroot -w /var/www/jolshiri/acme -d jolshiriabasons.site -d www.jolshiriabasons.site --deploy-hook "systemctl reload nginx" --non-interactive --agree-tos --register-unsafely-without-email`
   The existing `certbot.timer` renews it; the hook only reloads nginx.
7. nginx final (HTTPS):
   `sed "s/DOMAIN/jolshiriabasons.site/g" /root/jolshiri/deploy/hetzner/nginx.conf > /etc/nginx/sites-available/jolshiri.conf && nginx -t && systemctl reload nginx`
8. Check every other site still answers (section 8 of SHARED_SERVER_DEPLOY.md).
9. Administrator: `cd /root/jolshiri && .venv/bin/python manage.py createsuperuser` (the owner types the password).

Do not run `seed_demo` on the server: it creates demo accounts with known passwords. `setup_live` adds
only base data (plans with example prices, sectors 1-18, document types, staff groups, chart of
accounts). Set the real fees, bank account and SSLCommerz store in `/django-admin/`.

## Updates

Mac: unzip over the local repo, commit, push. Server:
`ssh root@167.233.74.176 'sh /root/jolshiri/deploy/hetzner/deploy.sh'`

`deploy.sh` restarts only `jolshiri-web`.

## Backups

`sh /root/jolshiri/deploy/hetzner/backup.sh` dumps only `jolshiri_db` and the jolshiri files into
`/root/backups`, keeping 14 days.

## Take offline / remove (only jolshiri)

- Offline: `rm /etc/nginx/sites-enabled/jolshiri.conf && nginx -t && systemctl reload nginx && systemctl stop jolshiri-web jolshiri-housekeeping.timer`
- Full removal needs the owner's confirmation; see section 10 of SHARED_SERVER_DEPLOY.md.

## Jolshiri One (Gemini)

- Set or change the key (asked in the terminal, never shown or sent in chat):
  `ssh -t hetzner 'sh /root/jolshiri/deploy/hetzner/set_gemini_key.sh'`
- Test it any time: `ssh hetzner 'cd /root/jolshiri && .venv/bin/python manage.py assistant_check'`
- Free tier: a few requests per minute **per Google Cloud project**; more keys from the same project add nothing.
  For more capacity add keys from different projects, comma separated.
- Limits (in `.env`, optional): `GEMINI_RPM=12`, `GEMINI_RPD=900` per key; `ASSISTANT_MAX_INFLIGHT=3`;
  `ASSISTANT_GUEST_PER_HOUR=15`, `ASSISTANT_MEMBER_PER_HOUR=40`, `ASSISTANT_IP_PER_HOUR=80`;
  `GEMINI_MODELS=gemini-3.5-flash-lite,gemini-3.1-flash-lite`.
- Without a key, or when the allowance is used up, Jolshiri One answers from the platform guide, FAQs and live search.
- On the free tier Google may read prompts, so only a short, non-private summary of the member is sent
  (no email, phone, NID, address or payment details).
- Chats, saved answers and feedback are in Django admin under "Jolshiri One assistant".

## Demo data and photos

- `reset_demo.sh yes [factor]` downloads the free Unsplash photos (`fetch_demo_photos`, kept in
  `/root/jolshiri/demo_photos_real/`), then loads `seed_demo` and `seed_more --factor 10`.
- Review the photos at `https://DOMAIN/media/demo-photos-review.jpg`; to drop one, delete its id from
  `core/management/commands/demo_photo_sources.py` and the file from `demo_photos_real/`, then reset again.
- Photos: Unsplash License (free for commercial use, no permission or credit needed).
