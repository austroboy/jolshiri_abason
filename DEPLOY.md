# Deploying Jolshiri Abashon to a live server

> **Shared Hetzner server (167.233.74.176):** use `deploy/hetzner/README.md` instead of this file. It keeps
> every name under `jolshiri`, uses a Cloudflare origin certificate (no certbot) and never touches other projects.

This guide puts the platform on one Ubuntu 24.04 server with PostgreSQL, gunicorn, nginx and HTTPS.
Replace `jolshiri.example.bd` with the real domain. Commands run as a user with `sudo`.

A server with 2 CPU cores, 4 GB memory and 40 GB disk is enough to start. Keep uploads and backups
on a separate disk if possible.

## 1. Packages and user

```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-dev build-essential \
     postgresql nginx certbot python3-certbot-nginx gettext
sudo adduser --system --group --home /srv/jolshiri jolshiri
sudo usermod -aG www-data jolshiri
```

## 2. Database

```bash
sudo -u postgres psql -c "CREATE USER jolshiri WITH PASSWORD 'a-strong-password';"
sudo -u postgres psql -c "CREATE DATABASE jolshiri OWNER jolshiri;"
```

## 3. Code and settings

Copy the project to `/srv/jolshiri` (from the zip, or `git clone`), then:

```bash
cd /srv/jolshiri
sudo -u jolshiri python3 -m venv .venv
sudo -u jolshiri .venv/bin/pip install -r requirements-prod.txt
sudo -u jolshiri cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # paste into DJANGO_SECRET_KEY
sudo -u jolshiri nano .env
```

Set at least these values in `.env`:

```
DJANGO_SECRET_KEY=<the value printed above>
DJANGO_DEBUG=false
DJANGO_ALLOWED_HOSTS=jolshiri.example.bd
DJANGO_CSRF_TRUSTED_ORIGINS=https://jolshiri.example.bd
DJANGO_ADMINS=it@jolshiri.example.bd
DB_ENGINE=postgres
DB_NAME=jolshiri
DB_USER=jolshiri
DB_PASSWORD=a-strong-password
DB_HOST=localhost
CACHE_BACKEND=db
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.example.bd
EMAIL_HOST_USER=no-reply@jolshiri.example.bd
EMAIL_HOST_PASSWORD=...
DEFAULT_FROM_EMAIL=Jolshiri Abashon <no-reply@jolshiri.example.bd>
OTP_SHOW_ON_SCREEN=false
```

The site refuses to start with `DJANGO_DEBUG=false` and a weak secret key; that is on purpose.

Build the database, static files and the first administrator:

```bash
sudo -u jolshiri bash -c 'set -a; . ./.env; set +a
  .venv/bin/python manage.py migrate
  .venv/bin/python manage.py createcachetable
  .venv/bin/python manage.py collectstatic --noinput
  .venv/bin/python manage.py compilemessages -l bn
  .venv/bin/python manage.py createsuperuser'
sudo -u jolshiri mkdir -p media private_media
sudo chmod 750 private_media
```

Do **not** run `seed_demo` on the live server; it creates demo accounts with known passwords.

## 4. Application service and scheduled jobs

```bash
sudo cp deploy/jolshiri.service deploy/jolshiri-housekeeping.service deploy/jolshiri-housekeeping.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now jolshiri jolshiri-housekeeping.timer
sudo systemctl status jolshiri
```

The timer runs `manage.py housekeeping` every 15 minutes: renewal reminders and expiry, unconfirmed
payments, listing checks, tender closing, stay holds, release of host shares and deposit returns, service
request expiry and refunds, accounting catch-up, income earned over time, bank deductions, and overdue
support cases. See its output with `journalctl -u jolshiri-housekeeping`.

## 5. nginx and HTTPS

```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-available/jolshiri
sudo ln -s /etc/nginx/sites-available/jolshiri /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d jolshiri.example.bd
```

`private_media` (identity papers, ownership documents, chat files, ticket attachments) is never served by
nginx; the application checks who may open each file and records every access.

## 6. SSLCommerz

1. Get the store ID and password from SSLCommerz (sandbox first, then live).
2. Log in to `/django-admin/` → *Payment gateway setting*: choose *SSLCommerz sandbox*, enter the store
   ID and password, and set *public site address* to `https://jolshiri.example.bd`.
3. In the SSLCommerz merchant panel set the IPN address to `https://jolshiri.example.bd/payments/ipn/`.
4. Make a small test payment, check the receipt and the finance desk, then refund it from the admin.
5. Switch the mode to *SSLCommerz live*.
6. Enter the agreed charge rates under *Accounts and finance → SSLCommerz charge rates*, so the finance
   desk can compare expected and actual charges.

## 7. First settings for the Authority

In `/django-admin/`:

- *Site settings*: support phone, e-mail and office address.
- *Plans and fees*: fees, validity and grace period for each account type.
- *Sectors*: which sectors allow civilian purchase and short stays; *Plots*: the plot master list.
- *Document types*: papers required for each account type.
- *Service categories and fees*, *Stay rules*, *Finance settings* (VAT, fiscal year).
- *Bank accounts* with their deduction rules (maintenance fee, excise duty slabs, interest).
- *Groups*: give each staff member a role (Verification officer, Finance officer, Finance manager,
  Support agent, Dispute officer, Content editor, Gate security, Auditor).
- `/ops/content/`: rewrite About, Terms, Privacy and the refund policy with the Authority's final text.

## 8. Backups

```bash
sudo mkdir -p /srv/backups/jolshiri && sudo chown jolshiri /srv/backups/jolshiri
sudo -u jolshiri crontab -e
# add:  30 2 * * *  /srv/jolshiri/deploy/backup.sh
```

The script keeps a database dump and the uploaded files for 30 days. Copy `/srv/backups` to another
machine or cloud storage every day, and test a restore at least once:

```bash
pg_restore -h localhost -U jolshiri -d jolshiri_restore_test db-YYYYMMDD-HHMM.dump
```

## 9. Updating

```bash
cd /srv/jolshiri
# copy in the new code, then:
sudo -u jolshiri .venv/bin/pip install -r requirements-prod.txt
sudo -u jolshiri bash -c 'set -a; . ./.env; set +a; .venv/bin/python manage.py migrate && .venv/bin/python manage.py collectstatic --noinput && .venv/bin/python manage.py compilemessages -l bn'
sudo systemctl restart jolshiri
```

## 10. Checks before going live

```bash
sudo -u jolshiri bash -c 'set -a; . ./.env; set +a; .venv/bin/python manage.py check --deploy'
sudo -u jolshiri bash -c 'set -a; . ./.env; set +a; .venv/bin/python manage.py test'
```

`check --deploy` may still suggest HSTS for subdomains and preload; turn those on
(`SECURE_HSTS_INCLUDE_SUBDOMAINS=true`) only when every subdomain uses HTTPS.

- [ ] `DJANGO_DEBUG=false`, strong secret key, `OTP_SHOW_ON_SCREEN=false`
- [ ] HTTPS works and http redirects to https
- [ ] Real SMTP sends codes; an SMS gateway is connected through `NOTIFY_HOOK` if SMS is required
- [ ] SSLCommerz sandbox payment, IPN and refund tested, then switched to live
- [ ] Fees, sectors, plots, document types and charge rates entered
- [ ] Staff accounts created with the right roles; no demo accounts exist
- [ ] Backups run and a restore has been tested
- [ ] Terms, privacy and refund policy replaced with the approved text
