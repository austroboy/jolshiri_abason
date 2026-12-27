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
| TLS | `/etc/ssl/jolshiri/origin.pem`, `origin.key` (Cloudflare origin certificate) |
| nginx | `/etc/nginx/sites-available/jolshiri.conf` + symlink |
| systemd | `jolshiri-web.service`, `jolshiri-housekeeping.service` + `.timer` |
| Postgres | `jolshiri_db`, role `jolshiri_user` (LOGIN, NOSUPERUSER) |
| Redis | one free DB number of 5 or higher, cache only, key prefix `jolshiri` |
| Workers | gunicorn 2 workers x 2 threads |

No Celery: the scheduled jobs (renewals, expiries, payouts, bank deductions, accounting) run with
`manage.py housekeeping` from the `jolshiri-housekeeping.timer` every 15 minutes (hard rule 12 allows
a systemd timer named after the project). So there is no worker, beat or Celery queue, and only one
Redis DB is needed.

## First install (one command at a time)

Replace `DOMAIN` with the real domain and `N` with the free Redis DB number chosen from discovery.

1. Cloudflare: `A` records `DOMAIN` and `www` to `167.233.74.176`, proxied; SSL/TLS mode Full (strict).
2. Deploy key: `ssh-keygen -t ed25519 -N "" -f /root/.ssh/github_jolshiri -C jolshiri-deploy && cat /root/.ssh/github_jolshiri.pub`
   Add the printed public key in GitHub, repo Settings, Deploy keys (read-only). Then:
   `printf 'Host github-jolshiri\n    HostName github.com\n    User git\n    IdentityFile /root/.ssh/github_jolshiri\n    IdentitiesOnly yes\n' >> /root/.ssh/config`
3. Clone: `git clone git@github-jolshiri:austroboy/jolshiri_abason.git /root/jolshiri`
4. Packages: `cd /root/jolshiri && /root/.local/bin/uv venv --python 3.12 .venv && /root/.local/bin/uv pip install --python .venv/bin/python -r requirements-prod.txt`
5. Env: `cd /root/jolshiri && sh deploy/hetzner/make_env.sh DOMAIN N`
6. Database: `cd /root/jolshiri && sh deploy/hetzner/create_db.sh`
7. Folders: `mkdir -p /var/www/jolshiri/static /var/www/jolshiri/media /var/log/jolshiri /root/jolshiri/private_media && chown -R root:www-data /var/www/jolshiri && chmod -R 750 /var/www/jolshiri && chmod 700 /root/jolshiri/private_media`
8. Build: `cd /root/jolshiri && .venv/bin/python manage.py migrate --noinput && .venv/bin/python manage.py setup_live && .venv/bin/python manage.py collectstatic --noinput -v0 && .venv/bin/python manage.py check --deploy`
9. Services: `cp /root/jolshiri/deploy/hetzner/jolshiri-* /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now jolshiri-web jolshiri-housekeeping.timer && systemctl is-active jolshiri-web jolshiri-housekeeping.timer`
10. Socket test: `curl -s -o /dev/null -w "%{http_code}\n" --unix-socket /run/jolshiri/gunicorn.sock -H "Host: DOMAIN" -H "X-Forwarded-Proto: https" http://localhost/` (expect 200)
11. TLS: Cloudflare, SSL/TLS, Origin Server, Create certificate (DOMAIN and *.DOMAIN).
    `mkdir -p /etc/ssl/jolshiri`, then `nano /etc/ssl/jolshiri/origin.pem` and `nano /etc/ssl/jolshiri/origin.key`, then `chmod 600 /etc/ssl/jolshiri/*`. Never paste the key into chat.
12. nginx: `cp /root/jolshiri/deploy/hetzner/nginx.conf /etc/nginx/sites-available/jolshiri.conf && sed -i "s/DOMAIN/realdomain/g" /etc/nginx/sites-available/jolshiri.conf && ln -s /etc/nginx/sites-available/jolshiri.conf /etc/nginx/sites-enabled/jolshiri.conf && nginx -t && systemctl reload nginx`
    If `nginx -t` fails: do not reload. `rm /etc/nginx/sites-enabled/jolshiri.conf`, fix, try again.
13. Log rotation: `cp /root/jolshiri/deploy/hetzner/logrotate.conf /etc/logrotate.d/jolshiri`
14. Check every other site still answers (section 8 of SHARED_SERVER_DEPLOY.md).
15. Administrator: `cd /root/jolshiri && .venv/bin/python manage.py createsuperuser` (the owner types the password).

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
