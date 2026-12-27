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
