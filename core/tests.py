"""Smoke test: load the demo data and open the main pages of every account type."""
from django.core.management import call_command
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
