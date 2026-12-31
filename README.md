# Jolshiri Abashon Digital Platform

Django (MVT) web platform built from the SRS `JADP-SRS-001`. Delivered in 10 cumulative parts;
each zip contains everything from the earlier parts.

## Run on a Mac (one command)

Download `jolshiri-part-27.zip` to your Downloads folder, open **Terminal** and paste:

```bash
cd ~/Downloads && unzip -oq jolshiri-part-27.zip && cd jolshiri && bash run.sh
```

The browser opens at http://127.0.0.1:8000 by itself. Press `Ctrl+C` in Terminal to stop; run
`bash run.sh` again (from the `jolshiri` folder) to start next time. `bash run.sh --reset` starts again
with fresh demo data. You can also double-click `start.command` in Finder.

What the script does: finds Python 3.10 or newer (the Python that comes with macOS is 3.9, so if no
newer one is installed it downloads a private copy with `uv` into your home folder), creates a virtual
environment, installs packages, builds the database, loads the demo data and starts the server. The
first run needs an internet connection and takes one or two minutes; later runs start in seconds.

| Login | Password | Desk |
|---|---|---|
| admin@jolshiri.local | Admin@12345 | everything, `/ops/`, `/django-admin/` |
| finance@jolshiri.local | Finance@12345 | `/finance/` |
| support@jolshiri.local | Support@12345 | `/ops/` support, disputes, moderation, pages |
| officer@jolshiri.local | Officer@12345 | `/verification/staff/` |
| gate@jolshiri.local | Gate@12345 | `/gate/desk/` |
| owner@demo.local (owner and visitor accounts) | Demo@12345 | member side |
| visitor@demo.local, developer@demo.local, developer2@demo.local, service@demo.local | Demo@12345 | member side |

**Bangla:** press **বাংলা** at the top of any page. Every menu, page, form, button, status and on-screen
message is translated (about 2,350 texts in `locale/bn/`). Still in English: the text of automatic
notifications and e-mails, and anything members
or staff type (listings, demo content, CMS pages). Pages and help questions can be rewritten in Bangla
from `/ops/content/`.

Short stays are allowed only in sectors the Authority enables (demo: Sectors 4 and 7), set in the admin
under *Sectors*. In development the e-mail and SMS codes are shown on screen and printed in Terminal.

For the live server see **DEPLOY.md**.

## Parts

| Part | Contents | Status |
|---|---|---|
| 1 | Project base, design system, identity, email and mobile codes, login by email or mobile, one profile per type, profile switching, dashboards, notices | Done |
| 2 | Plans and fees set by admin, coupons and waivers, SSLCommerz payment with IPN and server validation, risk hold, renewals, grace and expiry, reminders, refunds, PDF receipts | Done |
| 3 | Document verification with officer queue and refund on rejection, sectors and plot master data, property listing with photos and ownership papers, review queue with duplicate warnings, home feed, search, saved searches with alerts, compare, privacy masking | Done |
| 4 | Developer (construction and joint venture) and interior tenders, sealed bids with revisions, questions and answers, side-by-side comparison, shortlist and final offers, award, projects with milestones, progress photos, changes and off-platform payments, developer portfolio, site visits | Done |
| 5 | WhatsApp-style messaging for paid members: chats linked to a property, tender or project, sent/delivered/read ticks, typing and last seen, photos, files and voice notes, reply, delete, pin, mute, archive, search, quick replies, away message, block and report, warning on off-platform payment requests, encrypted storage. No calls of any kind | Done |
| 6 | Short stays (Airbnb-style): host listing with approval, facilities, rules, weekend and seasonal prices, discounts, cleaning and extra-guest fees, deposit, calendar with blocks and iCal, instant or request booking, 15-minute date hold with no double booking, payment through SSLCommerz, three cancellation policies, host cancellation with penalty, date changes, guest ID register, problem reports, release of host share after check-in, damage claims, two-person host payouts, two-way reviews | Done |
| 7 | Service marketplace: categories and request fees set by admin, emergency requests, shop profiles with guide prices, technicians and sectors served, requests to chosen or best-matching shops, quotations and comparison, job tracking, completion code, warranty revisits, refund when no shop answers, reviews, yearly maintenance contracts with scheduled visits | Done |
| 8 | Accounting: double-entry ledger posted automatically from payments, refunds, stays and payouts; SSLCommerz charge rates with expected vs actual; bank deduction rules (fixed, percent, slab; yearly, half-yearly, quarterly, monthly) and interest with tax at source; gross and net income; VAT; guest money and host payables held separately; registration fees earned over the validity; settlements; bank reconciliation; month and year close; reports with CSV | Done |
| 9 | Admin overview with work queues; in-app notifications with bell, e-mail preferences and announcements; support tickets with answer deadlines; disputes between members with refund decisions; reported content and review moderation; audit log of settings, money, decisions and sign-ins; gate passes with QR codes, guard desk and automatic passes for stays and service jobs; editable pages, help questions and notices | Done |
| 10 | Full Bangla translation with Bangla fonts, one-command start on macOS (finds or installs Python), all-in-one `housekeeping` job, production settings (secret check, SMTP, shared cache, HSTS), deployment guide with gunicorn, nginx, HTTPS, systemd timer and backups, final checks | Done |
| 11 | New visual design across every page: lake-ink frame and contour-map motif, Anek Bangla headings and Hind Siliguri text (both bundled, same look in Bangla and English), map illustration of sectors around the lake on the home page, dashboard greeting band, split sign-in screens, compact search result cards, quieter hairline cards, tables, forms, banners and tabs, full-width layouts where there is no side column, keyboard focus and reduced-motion support | Done |
| 12-14 | Shared Hetzner deploy files (`deploy/hetzner/`), install script, Let's Encrypt webroot, PostgreSQL token-length fix | Done |
| 15 | Landing page rebuilt (photo hero with finder, trust strip, property tiles, stays, sector explorer, tenders, shops, roles, notices, call to action, full footer); new property, stay, tender and shop cards with hover motion; richer dashboards (earnings chart, upcoming guests, own properties, saved items, open tenders, activity); rendered demo photos; more demo owners, stays, tenders, shops and items waiting for officers; `reset_demo.sh` for the test server | Done |
| 16 | **Jolshiri One** assistant (Bangla, English, Banglish; knows each account type and the member's own status; live property, stay, tender and shop search; Gemini free tier with per-key minute and day limits, cooldown on 429, saved answers, per-person hourly limits and a platform guide that answers when Gemini is busy); chat button on every page, full screen on phones; mobile layout fixes on every page (single column, swipe galleries, scrolling tables, side menu for staff) | Done |
| 17 | About ten times more demo data (`seed_more`: about 200 more listings, 50 more stays with reviews, 45 more tenders with bids, 40 more shops, many visitors); real free photos from Unsplash downloaded on the server (`fetch_demo_photos`, with a review sheet), illustrations as fallback; Gemini key script accepts the new `AQ.` keys | Done |
| 18 | Home page hero with three real photos, a live listing card and the best-rated stay | Done |
| 19 | Ideas from nationwide property sites, sized for Jolshiri: flats for rent with monthly rent and a Rent tab, buyer requests ("what I want" posts that owners answer by message, with matching listings), listing numbers (JA-FLT-00012, searchable), featured listings set by staff, search by road, land area converter (katha, sq ft, decimal, bigha, sq m, acre) and home-loan EMI calculator, property guide pages (buying safely, registration and mutation, power of attorney, renting out), Jolshiri One knows rent, requests, units and the guide | Done |
| 20 | Services page rebuilt with 16 colour-coded groups and 75 categories in English and Bangla (tuition, Quran and Islamic learning, household help, security and staffing, health at home, IT, beauty, events, transport, professional help and the repair trades); providers can be shops, agencies or individuals (tutors and helpers need no trade licence), with gender and qualification; search by plain words (bua, darwan, hujur); staff supply board where agencies post trained darwans, helpers, drivers and nurses and buildings post needs; map of mosques, banks, ATMs, hospitals, pharmacies, schools, markets and more with "nearest to me" and Google Maps directions; renters (visitor accounts) can hire services; Jolshiri One finds tutors, guards and places | Done |
| 21 | Map tiles fixed: OpenStreetMap needs the site's address (referrer) with each tile request | Done |
| 22 | New How it works page in English and Bangla (four steps, what each account can do, how buying, stays, services, tenders and staff work, safety, renewal); every content page (about, terms, privacy, refund, stay rules, property guides) now has Bangla text, editable by staff | Done |
| 23 | New footer: Jolshiri One question band, contact details with address, English/Bangla switch, links grouped by Property, Living here, About and Help, payment methods row, back to top; all in Bangla too | Done |
| 24 | Home page sector explorer: all 18 sectors around the lake, shaded by how many listings each has, with dots for stays and open tenders; pointing at a sector (or tapping its number) shows for-sale, for-rent, stays, tenders and the starting price with links | Done |
| 25 | Home notice board: notices have a type with its own colour and icon (announcement, maintenance, health, transport, security, meeting), pinned and new badges, Bangla title and text; help desk card with office hours (set in site settings), call, email, Jolshiri One and the 999 emergency number | Done |
| 26 | Menu for visitors who are not logged in on phones and tablets (search plus all main pages); Jolshiri One always knows the whole platform (tuition, Quran teachers, household help, staff board, map, rent, joining as an individual), understands misspellings such as "tution", no longer mistakes "account" for AC, and old saved answers are dropped when its knowledge changes | Done |
| 27 | Updates show at once on phones that visited before: style and script files get a version code in their name on each deploy (no more stale cached CSS), and pages tell browsers to check for a fresh copy | Done |

## Payments (SSLCommerz)

The gateway starts in **demo mode**: a local page plays the part of SSLCommerz, so the whole flow
can be tried without merchant credentials. To use the real gateway, open
`/django-admin/` → *Payment gateway setting*, choose *SSLCommerz sandbox* (or *live*), and enter the
store ID and password. For the IPN to reach the server, set *public site address* to the site's
public https address. Fees, validity, grace period and reminder days are set under *Plans and fees*.

Schedule this once a day on the server (cron):

```bash
python manage.py housekeeping          # runs every job below in one go (every 15 minutes)
python manage.py process_memberships
python manage.py listing_housekeeping
python manage.py tender_housekeeping   # hourly is best
python manage.py stay_housekeeping     # every 15 minutes is best
python manage.py service_housekeeping  # hourly
python manage.py accounting_housekeeping  # hourly
python manage.py operations_housekeeping  # hourly
```

It moves ended registrations to grace and then expired, sends renewal reminders, re-checks
payments left unconfirmed for 15 minutes and follows refunds.

## Finance desk

Log in as `finance@jolshiri.local` and open `/finance/`. Every payment, refund, stay settlement, host
payout and penalty is written to the ledger by itself; nothing is typed twice. The admin sets, under
*Accounts and finance* in `/django-admin/`:

- *SSLCommerz charge rates*: the agreed percent (and any fixed amount) per method group, with the date
  it starts. The desk shows the expected charge next to what SSLCommerz actually kept.
- *Bank accounts* and their *deduction rules*: maintenance fee, excise duty (slabs on the highest
  balance), SMS charges and interest, each yearly, half-yearly, quarterly or monthly. They post on
  the due date and are then confirmed against the statement.
- *Finance settings*: VAT rate and which fees carry it, the fiscal year (July to June), and whether
  registration fees are earned day by day.

Gross income is income after refunds and without VAT. Net income is gross income less SSLCommerz
charges, bank deductions and running costs. Money held for guests and hosts is never counted as income.
The demo books start on 1 July 2025 with about 18 months of history; FY 2025-26 is closed.

## Staff roles

Staff log in with their own account and see only the desks their role allows. Roles are groups in
`/django-admin/` → *Groups*: Verification officer, Listing reviewer, Finance officer, Finance manager,
Support agent, Dispute officer, Content editor, Gate security and Auditor. A superuser sees everything.
Every change to fees, settings, money and decisions is kept in the audit log at `/ops/audit/`.

Demo coupons: `LAUNCH50` (half price on registration), `AUTHORITY100` (free visitor pass).

## Structure

- `config/` settings and URLs
- `core/` shared models (site settings, notices), home page, template tags
- `accounts/` identity (User), profiles, codes, login, dashboards
- `verification/` documents, officer queue, private file access log
- `listings/` properties, photos, ownership papers, search, saved items, review
- `bidding/` tenders, bids, projects, milestones, portfolio, site visits
- `messaging/` conversations, encrypted messages, reports
- `stays/` stay listings, calendar, bookings, guests, reviews, payouts
- `services/` service categories, shops, requests, quotations, jobs, contracts
- `accounting/` chart of accounts, journal, posting rules, bank rules, reconciliation, periods, reports
- `notifications/` in-app notifications and preferences
- `operations/` overview, support and disputes, moderation, audit log, gate passes, pages and help
- `payments/` plans, coupons, SSLCommerz client, payments, memberships, refunds, receipts
- `templates/`, `static/` interface

## Tests

```bash
source .venv/bin/activate && python manage.py test
```

## Private files

Identity and ownership papers are stored in `private_media/`, outside the public media folder,
and are opened only through a permission check. Every view is written to the document access log.
Back up `private_media/` together with the database.

## Messaging

Messages update every few seconds in the open chat (no extra server needed). Message text is
encrypted in the database with a key derived from `DJANGO_SECRET_KEY`; set a separate
`MESSAGE_KEY` in settings for production and never change it after launch, or old messages
cannot be read. Limits are in `config/settings.py` under `MESSAGING`. Staff can read a chat
only from a member's report, and each reading is recorded in the access log.
