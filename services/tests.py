from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from core.models import Sector
from payments import services as pay
from payments.models import Payment
from payments.sslcommerz import SSLCommerz
from services import logic
from services.forms import QuoteForm, ReviewForm
from services.models import (Invite, MaintenanceContract, ProviderInfo, ServiceCategory, ServiceOffering,
                             ServiceRequest)

User = get_user_model()
N = [0]


def member(kind, company=""):
    N[0] += 1
    u = User.objects.create_user(f"v{N[0]}@x.com", f"0161111{N[0]:04d}", "Pass@12345", full_name=f"P {N[0]}",
                                 email_verified=True, mobile_verified=True)
    return u, Profile.objects.create(user=u, kind=kind, display_name=u.full_name, company_name=company, status="active",
                                     is_verified=True, valid_until=timezone.now() + timedelta(days=90))


class ServiceTests(TestCase):
    def setUp(self):
        self.sector = Sector.objects.create(name="Sector 7", order=7)
        self.other_sector = Sector.objects.create(name="Sector 9", order=9)
        self.cat = ServiceCategory.objects.create(name="Plumbing", group="sanitary", request_fee=Decimal("200"),
                                                  emergency_fee=Decimal("600"), response_hours=24)
        self.ou, self.owner = member("owner")
        self.s1u, self.s1 = member("service", "Shop One")
        self.s2u, self.s2 = member("service", "Shop Two")
        self.s3u, self.s3 = member("service", "Far Shop")
        for s in (self.s1, self.s2, self.s3):
            ServiceOffering.objects.create(provider=s, category=self.cat, title="Leak", price_from=500)
        far = ProviderInfo.objects.create(profile=self.s3)
        far.sectors.add(self.other_sector)

    def new_request(self, emergency=False, shops=None):
        r = ServiceRequest.objects.create(owner=self.owner, category=self.cat, sector=self.sector, address="Road 1",
                                          title="Leak", preferred_date=timezone.localdate(), emergency=emergency)
        p = logic.submit(r, shops or [])
        vid = pay.mock_val_id()
        p.gateway_data = {"mock_val_id": vid}
        p.status = "pending"
        p.save()
        mock = SSLCommerz(SimpleNamespace(mode="mock", store_id="", store_password=""))
        pay.apply_validation(p.pk, mock._mock_validate(vid))
        r.refresh_from_db()
        return r

    def quote(self, r, shop, amount="1500", warranty="30"):
        f = QuoteForm({"amount": amount, "visit_charge": "0", "arrival": "Today", "warranty_days": warranty})
        self.assertTrue(f.is_valid(), f.errors)
        return logic.quote(r, shop, f)

    def test_fee_from_admin_and_emergency(self):
        r = self.new_request()
        self.assertEqual(r.payment.amount, Decimal("200"))
        self.assertEqual(r.status, "open")
        ProviderInfo.objects.create(profile=self.s1, emergency=True)
        r2 = self.new_request(emergency=True, shops=[self.s1.pk])
        self.assertEqual(r2.payment.amount, Decimal("600"))

    def test_only_matching_sector_shops_invited(self):
        r = self.new_request()
        invited = set(r.invites.values_list("provider_id", flat=True))
        self.assertEqual(invited, {self.s1.pk, self.s2.pk})

    def test_address_hidden_until_chosen(self):
        r = self.new_request()
        self.client.force_login(self.s1u)
        s = self.client.session
        s["active_profile_id"] = self.s1.pk
        s.save()
        self.assertNotContains(self.client.get(r.get_absolute_url()), "Road 1")
        q = self.quote(r, self.s1)
        logic.accept(r, q)
        self.assertContains(self.client.get(r.get_absolute_url()), "Road 1")

    def test_full_job_with_completion_code_and_warranty(self):
        r = self.new_request()
        q1 = self.quote(r, self.s1, "1500", "60")
        self.quote(r, self.s2, "1200")
        r.refresh_from_db()
        self.assertEqual(r.status, "quoted")
        logic.accept(r, q1)
        self.assertEqual(Invite.objects.get(request=r, provider=self.s2).status, "lost")
        logic.advance(r, self.s1, "on_the_way")
        logic.advance(r, self.s1, "in_progress")
        with self.assertRaises(logic.ServiceError):
            logic.advance(r, self.s2, "done")
        logic.advance(r, self.s1, "done", code="0000" if r.completion_code != "0000" else "1111")
        r.refresh_from_db()
        self.assertEqual(r.status, "done")
        logic.confirm(r)
        r.refresh_from_db()
        self.assertEqual(r.warranty_until, timezone.localdate() + timedelta(days=60))
        child = logic.revisit(r, "Leaking again")
        self.assertEqual(child.fee, 0)
        self.assertEqual(child.chosen, self.s1)
        rf = ReviewForm({"overall": 4, "text": "Good"})
        self.assertTrue(rf.is_valid())
        logic.save_review(r, self.owner, rf)
        self.assertEqual(ProviderInfo.objects.get(profile=self.s1).rating, Decimal("4.00"))

    def test_correct_code_confirms_at_once(self):
        r = self.new_request(shops=[self.s1.pk])
        logic.accept(r, self.quote(r, self.s1))
        logic.advance(r, self.s1, "in_progress")
        logic.advance(r, self.s1, "done", code=r.completion_code)
        r.refresh_from_db()
        self.assertEqual(r.status, "confirmed")

    def test_no_response_refunds_fee(self):
        r = self.new_request()
        ServiceRequest.objects.filter(pk=r.pk).update(respond_by=timezone.now() - timedelta(minutes=1))
        self.assertEqual(logic.expire_unanswered(), 1)
        r.refresh_from_db()
        self.assertEqual(r.status, "expired")
        self.assertEqual(r.payment.status, Payment.Status.REFUNDED)

    def test_cancel_after_quote_keeps_fee(self):
        r = self.new_request()
        self.quote(r, self.s1)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(logic.cancel(r, "changed mind"), 0)

    def test_contract_schedules_visit(self):
        from listings.models import Property
        prop = Property.objects.create(owner=self.owner, kind="building", title="B", sector=self.sector, road="1",
                                       plot_no="1", floors=6)
        c = MaintenanceContract.objects.create(owner=self.owner, provider=self.s1, property=prop, category=self.cat,
                                               scope="Pump check", visits_per_year=4, yearly_price=12000,
                                               start=timezone.localdate(), end=timezone.localdate() + timedelta(days=365),
                                               next_visit=timezone.localdate() + timedelta(days=3), status="active")
        self.assertEqual(logic.schedule_contract_visits(), 1)
        self.assertEqual(ServiceRequest.objects.filter(contract=c, chosen=self.s1, fee=0).count(), 1)


class CatalogStaffPlacesTests(TestCase):
    """Part 20: colour-coded groups, individuals and agencies, the staff supply board and the map."""

    def setUp(self):
        from services import catalog
        catalog.install()
        self.sector = Sector.objects.create(name="Sector 7", order=7)
        self.tutor_cat = ServiceCategory.objects.get(name="Home tutor (SSC and HSC)")
        self.guard_cat = ServiceCategory.objects.get(name="Security guard (darwan)")
        self.tu, self.tutor = member("service")
        ProviderInfo.objects.create(profile=self.tutor, provider_type="individual", gender="female",
                                    qualification="MSc in Mathematics")
        ServiceOffering.objects.create(provider=self.tutor, category=self.tutor_cat, title="Maths", price_from=5000,
                                       unit="month")
        self.au, self.agency = member("service", "Shield Security")
        ProviderInfo.objects.create(profile=self.agency, provider_type="company")
        ServiceOffering.objects.create(provider=self.agency, category=self.guard_cat, title="Guards", price_from=15000)
        self.ou, self.owner = member("owner")

    def login(self, user, profile):
        self.client.force_login(user)
        s = self.client.session
        s["active_profile_id"] = profile.pk
        s.save()

    def test_catalog_groups_and_bangla(self):
        from django.utils import translation
        self.assertGreater(ServiceCategory.objects.count(), 70)
        self.assertTrue(self.guard_cat.staffing)
        self.assertEqual(self.tutor_cat.meta["colour"], "#4C5FD5")
        self.assertNotEqual(self.tutor_cat.meta["colour"], ServiceCategory.objects.get(name="Housemaid (bua)").meta["colour"])
        with translation.override("bn"):
            self.assertIn("গৃহশিক্ষক", self.tutor_cat.label)

    def test_directory_filters(self):
        url = reverse("services:directory")
        r = self.client.get(url, {"group": "education"})
        self.assertContains(r, self.tutor.display_name)
        self.assertNotContains(r, "Shield Security")
        self.assertContains(self.client.get(url, {"type": "company"}), "Shield Security")
        self.assertNotContains(self.client.get(url, {"type": "company"}), "MSc in Mathematics")
        self.assertContains(self.client.get(url, {"female": "1"}), "MSc in Mathematics")
        self.assertContains(self.client.get(url, {"q": "darwan"}), "Shield Security")
        self.assertContains(self.client.get(url, {"q": "tutor"}), "MSc in Mathematics")
        r = self.client.get(reverse("services:shop", args=[self.tutor.pk]))
        self.assertContains(r, "MSc in Mathematics")

    def test_individual_signup_needs_no_trade_licence(self):
        from verification.models import DocumentType
        DocumentType.objects.create(name="NID or passport", kinds="owner,service", required=True)
        DocumentType.objects.create(name="Trade licence", kinds="developer,service", required=True,
                                    provider_types="shop,company")
        u = User.objects.create_user("new@x.com", "01611119999", "Pass@12345", full_name="Hafez Rahim",
                                     email_verified=True, mobile_verified=True)
        self.client.force_login(u)
        r = self.client.post(reverse("accounts:add_profile", args=["service"]),
                             {"provider_type": "individual", "display_name": "Hafez Rahim", "bio": "Quran teacher"})
        self.assertEqual(r.status_code, 302)
        p = Profile.objects.get(user=u, kind="service")
        self.assertEqual(p.provider_info.provider_type, "individual")
        names = [d.name for d in DocumentType.for_profile(p)]
        self.assertEqual(names, ["NID or passport"])
        r = self.client.post(reverse("accounts:add_profile", args=["service"]), {"provider_type": "shop",
                                                                                "display_name": "X"})
        self.assertEqual(r.status_code, 302)  # already has a service account

    def test_shop_signup_still_needs_licence(self):
        u = User.objects.create_user("shop@x.com", "01611118888", "Pass@12345", full_name="Shop Man",
                                     email_verified=True, mobile_verified=True)
        self.client.force_login(u)
        r = self.client.post(reverse("accounts:add_profile", args=["service"]), {"provider_type": "shop",
                                                                                "display_name": "Shop Man"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Profile.objects.filter(user=u, kind="service").exists())

    def test_staff_board_flow(self):
        from messaging.models import Conversation
        from services.models import StaffNeed, StaffOffer
        self.login(self.au, self.agency)
        r = self.client.post(reverse("services:staff_offer_new"), {
            "category": self.guard_cat.pk, "title": "Night guards, ex-army", "available": 6, "shift": "night",
            "min_experience": 3, "qualifications": "Police verified", "monthly_rate": "16000"})
        o = StaffOffer.objects.get()
        self.assertRedirects(r, o.get_absolute_url())
        r = self.client.post(reverse("services:staff_offer_new"), {
            "category": self.guard_cat.pk, "title": "Call us", "available": 1, "shift": "day", "min_experience": 0,
            "note": "Call 01711111111"})
        self.assertEqual(r.status_code, 200)
        self.login(self.ou, self.owner)
        self.assertContains(self.client.get(reverse("services:staff_board")), "Night guards, ex-army")
        r = self.client.post(reverse("services:staff_need_new"), {
            "category": self.guard_cat.pk, "count": 2, "shift": "night", "sector": self.sector.pk,
            "requirements": "Ex-army preferred", "budget": "17000"})
        n = StaffNeed.objects.get()
        self.assertRedirects(r, n.get_absolute_url())
        self.assertContains(self.client.get(n.get_absolute_url()), "Night guards, ex-army")  # matching agencies
        self.assertContains(self.client.get(o.get_absolute_url()), "Message the agency")
        self.login(self.au, self.agency)
        self.assertContains(self.client.get(n.get_absolute_url()), "Offer your staff")
        self.client.get(reverse("messaging:start", args=[self.owner.pk]) + f"?about=staffneed:{n.pk}")
        c = Conversation.objects.get()
        self.assertEqual(c.context_type, "staffneed")
        self.assertEqual(c.context[2], n.get_absolute_url())
        self.login(self.ou, self.owner)
        self.client.post(n.get_absolute_url(), {"filled": "1"})
        n.refresh_from_db()
        self.assertEqual(n.status, "filled")

    def test_visitor_can_request_a_tutor(self):
        vu, visitor = member("visitor")
        self.login(vu, visitor)
        r = self.client.get(reverse("services:new_request") + f"?shop={self.tutor.pk}")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Tuition and learning")  # categories grouped in the drop-down

    def test_places_map(self):
        from places import demo
        from places.models import Place
        demo.install()
        r = self.client.get(reverse("places:map"))
        self.assertContains(r, "Jolshiri Central Mosque")
        self.assertContains(r, "https://www.google.com/maps/dir/?api=1&amp;destination=")
        first = r.context["places"][0]
        self.assertEqual(first.kind, "mosque")
        self.assertEqual(len(r.context["data"]), Place.objects.count())
        from assistant.retrieval import run_search, search_intent
        rows, url = run_search(search_intent("ATM booth kothay?"))
        self.assertTrue(rows and url.endswith("kind=atm"))
