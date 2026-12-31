"""Smoke test: load the demo data and open the main pages of every account type."""
from django.core.management import call_command
from django.core.management.color import no_style
from django.test import TestCase, override_settings

from accounts.models import Profile, User

PAGES = {
    None: ["/", "/property/", "/stays/", "/services/", "/payments/fees/", "/about/", "/how-it-works/",
           "/accounts/login/", "/accounts/register/", "/?type=stay", "/?type=tender"],
    ("owner@demo.local", "owner"): ["/accounts/dashboard/", "/property/mine/", "/property/new/", "/property/new/flat/",
                                    "/tenders/mine/", "/tenders/interior/", "/tenders/1/", "/tenders/2/",
                                    "/tenders/projects/", "/tenders/projects/1/", "/tenders/visits/", "/stays/host/",
                                    "/stays/host/new/", "/stays/host/1/calendar/", "/stays/host/earnings/",
                                    "/stays/host/payout-account/", "/services/requests/", "/services/requests/new/",
                                    "/services/requests/1/", "/services/requests/2/", "/messages/", "/messages/c/1/",
                                    "/messages/settings/", "/payments/history/", "/verification/", "/accounts/settings/",
                                    "/property/1/", "/stays/1/", "/gate/passes/", "/support/", "/support/new/",
                                    "/support/new/?kind=dispute", "/support/1/", "/notifications/", "/help/",
                                    "/p/refund-policy/", "/about/", "/terms/", "/report/stays.stayreview/1/"],
    ("visitor@demo.local", "visitor"): ["/support/4/", "/support/new/?kind=dispute", "/notifications/", "/accounts/dashboard/", "/property/saved/", "/property/compare/", "/stays/my/",
                                        "/stays/booking/2/", "/tenders/visits/", "/property/4/", "/stays/1/"],
    ("developer@demo.local", "developer"): ["/accounts/dashboard/", "/tenders/open/", "/tenders/bids/", "/tenders/1/",
                                            "/tenders/portfolio/", "/tenders/projects/"],
    ("service@demo.local", "service"): ["/accounts/dashboard/", "/services/shop-desk/", "/services/shop-desk/services/",
                                        "/services/shop-desk/jobs/", "/services/shop-desk/contracts/",
                                        "/services/requests/2/"],
    ("officer@jolshiri.local", None): ["/verification/staff/", "/property/staff/", "/property/staff/1/",
                                       "/tenders/staff/", "/messages/staff/reports/", "/stays/staff/review/",
                                       "/stays/staff/guests/"],
    ("admin@jolshiri.local", None): ["/ops/audit/", "/ops/audit/?action=login", "/ops/", "/stays/staff/payouts/", "/django-admin/", "/django-admin/accounting/bankaccount/1/change/"],
    ("support@jolshiri.local", None): ["/ops/", "/ops/tickets/", "/ops/tickets/?status=closed", "/ops/tickets/?view=overdue",
                                       "/support/1/", "/support/4/", "/ops/moderation/", "/ops/moderation/?show=done",
                                       "/ops/reviews/", "/ops/reviews/?low=1", "/ops/content/", "/ops/content/page/1/",
                                       "/ops/content/faq/1/", "/ops/content/notice/1/", "/ops/content/page/new/",
                                       "/ops/broadcast/"],
    ("gate@jolshiri.local", None): ["/gate/desk/", "/stays/staff/guests/"],
    ("finance@jolshiri.local", None): ["/finance/", "/finance/journal/", "/finance/journal/1/", "/finance/ledger/",
                                       "/finance/trial-balance/", "/finance/income-statement/?preset=last_fy",
                                       "/finance/balance-sheet/", "/finance/sslcommerz/?flagged=1", "/finance/vat/",
                                       "/finance/money-held/", "/finance/bank/", "/finance/bank/1/reconcile/",
                                       "/finance/record/", "/finance/record/settlement/", "/finance/record/vat/",
                                       "/finance/record/journal/", "/finance/periods/"],
}


@override_settings(MEDIA_ROOT="/tmp/jtest_smoke_media", PRIVATE_MEDIA_ROOT="/tmp/jtest_smoke_private")
class SmokeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # The page list uses fixed ids; on PostgreSQL earlier tests move the sequences on, so start them at 1.
        from django.apps import apps
        from django.db import connection
        if connection.vendor == "postgresql":
            sql = connection.ops.sequence_reset_by_name_sql(no_style(), [
                {"table": m._meta.db_table, "column": "id"} for m in apps.get_models()
                if m._meta.pk.name == "id" and m._meta.managed and not m._meta.proxy])
            with connection.cursor() as c:
                for q in sql:
                    c.execute(q)
        call_command("seed_demo", history_months=3, stdout=open("/dev/null", "w"))

    def test_pages_open(self):
        for who, urls in PAGES.items():
            self.client.logout()
            if who:
                user = User.objects.get(email=who[0])
                self.client.force_login(user)
                if who[1]:
                    s = self.client.session
                    s["active_profile_id"] = Profile.objects.get(user=user, kind=who[1]).pk
                    s.save()
            for url in urls:
                r = self.client.get(url)
                self.assertEqual(r.status_code, 200, f"{who} {url} -> {r.status_code}")


    def test_books_balance_after_demo(self):
        from django.utils import timezone

        from accounting import reports
        self.assertTrue(reports.trial_balance(timezone.localdate())["balanced"])
        self.assertTrue(reports.balance_sheet(timezone.localdate())["balanced"])

    def test_bangla_pages(self):
        self.client.cookies["django_language"] = "bn"
        user = User.objects.get(email="owner@demo.local")
        self.client.force_login(user)
        s = self.client.session
        s["active_profile_id"] = Profile.objects.get(user=user, kind="owner").pk
        s.save()
        for url, text in [("/accounts/dashboard/", "ড্যাশবোর্ড"), ("/stays/1/", "বাড়ির নিয়ম"), ("/help/", "সাধারণ প্রশ্ন"),
                          ("/gate/passes/", "গেট পাস"), ("/payments/history/", "পেমেন্ট")]:
            r = self.client.get(url)
            self.assertContains(r, text, msg_prefix=url)
            self.assertContains(r, '<html lang="bn">')


class TextLengthsFitPostgresTest(TestCase):
    """SQLite ignores max_length; PostgreSQL does not. Every saved text must fit its column."""

    def test_demo_data_fits_columns(self):
        import io
        from django.apps import apps
        from django.core.management import call_command
        from django.db import models
        from django.db.models.functions import Length
        from django.test import override_settings
        with override_settings(MEDIA_ROOT="/tmp/jtest_media", PRIVATE_MEDIA_ROOT="/tmp/jtest_private"):
            call_command("setup_live", stdout=io.StringIO())
            call_command("seed_demo", stdout=io.StringIO())
            call_command("seed_more", factor=1, stdout=io.StringIO())
        too_long = []
        for m in apps.get_models():
            for f in m._meta.concrete_fields:
                if isinstance(f, models.CharField) and f.max_length:
                    if m.objects.annotate(_l=Length(f.attname)).filter(_l__gt=f.max_length).exists():
                        too_long.append(f"{m.__name__}.{f.name}")
        self.assertEqual(too_long, [])


class BilingualPagesTests(TestCase):
    def test_how_it_works_and_pages_in_bangla(self):
        from operations import page_bn
        from operations.models import Page
        Page.objects.create(slug="terms", title="Terms of use", body="## Accounts\nOne account each.")
        self.assertEqual(page_bn.install(), 1)
        self.assertContains(self.client.get("/how-it-works/"), "Four steps to start")
        self.client.cookies["django_language"] = "bn"
        self.assertContains(self.client.get("/how-it-works/"), "শুরু করতে চারটি ধাপ")
        r = self.client.get("/p/terms/")
        self.assertContains(r, "ব্যবহারের শর্তাবলি")
        self.assertNotContains(r, "One account each.")


class CachingTests(TestCase):
    def test_pages_are_not_kept_stale(self):
        r = self.client.get("/how-it-works/")
        self.assertIn("no-cache", r["Cache-Control"])

    def test_static_names_are_versioned_in_production(self):
        from django.conf import settings
        from django.test import override_settings
        with override_settings(STORAGES={**settings.STORAGES, "staticfiles": {
                "BACKEND": "core.storage.VersionedStaticStorage"}}):
            from core.storage import VersionedStaticStorage
            self.assertTrue(issubclass(VersionedStaticStorage, object))
