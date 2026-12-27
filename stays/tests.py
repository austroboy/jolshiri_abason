from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from core.models import Sector
from listings.models import Property
from payments import services as pay
from payments.models import Payment
from payments.sslcommerz import SSLCommerz
from stays import services
from stays.forms import GuestForm
from stays.models import Booking, HostPenalty, Payout, PayoutAccount, SeasonalPrice, StayListing

User = get_user_model()
N = [0]


def member(kind):
    N[0] += 1
    u = User.objects.create_user(f"s{N[0]}@x.com", f"0171111{N[0]:04d}", "Pass@12345", full_name=f"Person {N[0]}",
                                 email_verified=True, mobile_verified=True)
    return u, Profile.objects.create(user=u, kind=kind, display_name=u.full_name, status="active", is_verified=True,
                                     valid_until=timezone.now() + timedelta(days=90))


def next_weekday(wd, start=None):
    d = (start or timezone.localdate()) + timedelta(days=10)
    while d.weekday() != wd:
        d += timedelta(days=1)
    return d


class StayTests(TestCase):
    def setUp(self):
        self.sector = Sector.objects.create(name="Sector 7", order=7, stays_enabled=True)
        self.hu, self.host = member("owner")
        self.gu, self.guest = member("visitor")
        flat = Property.objects.create(owner=self.host, kind="flat", title="Flat", sector=self.sector, road="1",
                                       plot_no="2", size_sqft=1500, completion="complete", status="published")
        self.s = StayListing.objects.create(host=self.host, property=flat, title="Lake flat", description="x",
                                            base_price=Decimal("5000"), weekend_price=Decimal("6000"),
                                            weekly_discount=Decimal("10"), cleaning_fee=Decimal("1000"),
                                            extra_guest_fee=Decimal("500"), extra_guest_after=2,
                                            security_deposit=Decimal("3000"), status="active", max_guests=6,
                                            cancellation_policy="moderate")

    def pay(self, b):
        vid = pay.mock_val_id()
        b.payment.gateway_data = {"mock_val_id": vid}
        b.payment.status = "pending"
        b.payment.save()
        mock = SSLCommerz(SimpleNamespace(mode="mock", store_id="", store_password=""))
        with self.captureOnCommitCallbacks(execute=True):
            pay.apply_validation(b.payment.pk, mock._mock_validate(vid))
        b.refresh_from_db()
        return b

    def book(self, ci, nights=3, guests=2):
        b = services.hold(self.s, self.guest, ci, ci + timedelta(days=nights), guests)
        return self.pay(b)

    # price
    def test_price_weekend_season_discount_extra(self):
        fri = next_weekday(4)
        q = services.quote(self.s, fri, fri + timedelta(days=2), 2)  # Fri + Sat
        self.assertEqual(q["nightly_total"], Decimal("12000"))
        q = services.quote(self.s, fri, fri + timedelta(days=1), 4)
        self.assertEqual(q["extra_guest_total"], Decimal("1000"))
        mon = next_weekday(0)
        SeasonalPrice.objects.create(listing=self.s, name="Eid", start=mon, end=mon, price=Decimal("9000"))
        self.assertEqual(services.quote(self.s, mon, mon + timedelta(days=1), 1)["nightly_total"], Decimal("9000"))
        q = services.quote(self.s, mon + timedelta(days=1), mon + timedelta(days=8), 1)
        self.assertEqual(q["discount"], (q["nightly_total"] * Decimal("0.10")).quantize(Decimal("0.01")))
        self.assertEqual(q["pay_now"], q["stay_total"] + Decimal("3000"))

    # no double booking
    def test_same_dates_cannot_be_held_twice(self):
        ci = timezone.localdate() + timedelta(days=10)
        services.hold(self.s, self.guest, ci, ci + timedelta(days=2), 2)
        _u, other = member("visitor")
        with self.assertRaises(services.StayError):
            services.hold(self.s, other, ci + timedelta(days=1), ci + timedelta(days=3), 2)

    def test_expired_hold_frees_dates(self):
        ci = timezone.localdate() + timedelta(days=10)
        b = services.hold(self.s, self.guest, ci, ci + timedelta(days=2), 2)
        Booking.objects.filter(pk=b.pk).update(hold_expires_at=timezone.now() - timedelta(minutes=1))
        _u, other = member("visitor")
        services.hold(self.s, other, ci, ci + timedelta(days=2), 2)

    def test_late_payment_for_taken_dates_is_refunded(self):
        ci = timezone.localdate() + timedelta(days=10)
        b1 = services.hold(self.s, self.guest, ci, ci + timedelta(days=2), 2)
        Booking.objects.filter(pk=b1.pk).update(hold_expires_at=timezone.now() - timedelta(minutes=1))
        _u, other = member("visitor")
        self.pay(services.hold(self.s, other, ci, ci + timedelta(days=2), 2))
        b1 = self.pay(Booking.objects.get(pk=b1.pk))
        self.assertEqual(b1.status, "expired")
        self.assertEqual(b1.payment.status, Payment.Status.REFUNDED)

    def test_instant_booking_confirms(self):
        b = self.book(timezone.localdate() + timedelta(days=10))
        self.assertEqual(b.status, "confirmed")
        self.assertEqual(b.payment.amount, b.stay_total + b.deposit)

    def test_request_declined_refunds_all(self):
        self.s.instant_book = False
        self.s.save()
        b = self.book(timezone.localdate() + timedelta(days=10))
        self.assertEqual(b.status, "requested")
        with self.captureOnCommitCallbacks(execute=True):
            services.host_answer(b, False)
        b.payment.refresh_from_db()
        self.assertEqual(b.payment.status, Payment.Status.REFUNDED)

    # cancellation
    def test_moderate_policy(self):
        b = self.book(timezone.localdate() + timedelta(days=10))
        r, kept, pct = services.refund_for_guest_cancel(b)
        self.assertEqual((pct, kept), (100, 0))
        r, kept, pct = services.refund_for_guest_cancel(b, today=b.check_in - timedelta(days=2))
        self.assertEqual(pct, 50)
        self.assertEqual(kept, ((b.stay_total - b.cleaning_fee) / 2).quantize(Decimal("0.01")))
        r, kept, pct = services.refund_for_guest_cancel(b, today=b.check_in)
        self.assertEqual(pct, 0)
        self.assertEqual(r, b.cleaning_fee)

    def test_guest_cancel_refunds_by_policy_plus_deposit(self):
        b = self.book(timezone.localdate() + timedelta(days=3))
        expected_stay, kept, _p = services.refund_for_guest_cancel(b)
        with self.captureOnCommitCallbacks(execute=True):
            refund = services.cancel_by_guest(b)
        self.assertEqual(refund, expected_stay + b.deposit)
        b.refresh_from_db()
        self.assertEqual(b.kept_stay_amount, kept)
        self.assertEqual(b.commission, (kept * Decimal("0.10")).quantize(Decimal("0.01")))

    def test_host_cancel_full_refund_block_and_penalty(self):
        b = self.book(timezone.localdate() + timedelta(days=10))
        with self.captureOnCommitCallbacks(execute=True):
            services.cancel_by_host(b, "Pipe burst")
        b.payment.refresh_from_db()
        self.assertEqual(b.payment.status, Payment.Status.REFUNDED)
        self.assertFalse(services.is_available(self.s, b.check_in, b.check_out))
        self.assertTrue(HostPenalty.objects.filter(host=self.host).exists())

    # after the stay
    def test_release_deposit_and_payout(self):
        b = self.book(timezone.localdate() + timedelta(days=10))
        later = b.checkin_dt + timedelta(hours=25)
        services.release_due(now=later)
        b.refresh_from_db()
        self.assertEqual(b.status, "checked_in")
        services.release_due(now=timezone.make_aware(datetime.combine(b.check_out + timedelta(days=1), datetime.min.time())))
        b.refresh_from_db()
        self.assertEqual(b.status, "completed")
        services.return_deposits(now=timezone.make_aware(datetime.combine(b.check_out + timedelta(days=4), datetime.min.time())))
        b.refresh_from_db()
        self.assertEqual(b.deposit_status, "returned")
        self.assertEqual(b.host_share, b.stay_total - b.commission)
        # payout: account, cooling, two people
        su = User.objects.create_user("f1@x.com", "01900000001", "Pass@12345", full_name="F1", is_staff=True)
        su2 = User.objects.create_user("f2@x.com", "01900000002", "Pass@12345", full_name="F2", is_staff=True)
        acc = PayoutAccount.objects.create(profile=self.host, account_name=self.hu.full_name, account_number="123456",
                                           name_checked=True)
        with self.assertRaises(services.StayError):
            services.prepare_payout(self.host, su)  # cooling period
        acc.changed_at = timezone.now() - timedelta(days=5)
        acc.save()
        p = services.prepare_payout(self.host, su)
        self.assertEqual(p.amount, b.host_share)
        with self.assertRaises(services.StayError):
            services.approve_payout(p, su)
        services.approve_payout(p, su2)
        services.mark_paid(p, "TRX1")
        self.assertEqual(Payout.objects.get().status, "paid")

    def test_damage_claim(self):
        b = self.book(timezone.localdate() + timedelta(days=10))
        Booking.objects.filter(pk=b.pk).update(status="completed", deposit_status="claimed", deposit_claim=Decimal("2000"))
        b.refresh_from_db()
        su = User.objects.create_user("f1@x.com", "01900000001", "Pass@12345", full_name="F1", is_staff=True)
        services.settle_claim(b, Decimal("1500"), su)
        b.refresh_from_db()
        self.assertEqual(b.deposit_to_host, Decimal("1500"))
        self.assertEqual(b.payment.refunds.last().amount, Decimal("1500"))

    def test_foreign_guest_needs_passport_and_visa(self):
        f = GuestForm({"full_name": "A", "id_type": "nid", "id_number": "1", "nationality": "Indian"})
        self.assertFalse(f.is_valid())

    def test_date_change_cheaper_refunds_difference(self):
        ci = next_weekday(0)
        b = self.book(ci, nights=3)
        q, diff = services.change_quote(b, ci, ci + timedelta(days=2), 2)
        self.assertLess(diff, 0)

    def test_guest_register_needs_permission(self):
        self.client.force_login(self.gu)
        self.assertEqual(self.client.get(reverse("stays:guest_register")).status_code, 403)
        st = User.objects.create_user("g@x.com", "01900000009", "Pass@12345", full_name="Gate", is_staff=True)
        st.user_permissions.add(Permission.objects.get(codename="view_guest_register"))
        self.client.force_login(st)
        self.assertEqual(self.client.get(reverse("stays:guest_register") + "?format=csv").status_code, 200)

    def test_reserve_view_and_address_hidden_until_confirmed(self):
        self.client.force_login(self.gu)
        s = self.client.session
        s["active_profile_id"] = self.guest.pk
        s.save()
        ci = timezone.localdate() + timedelta(days=10)
        r = self.client.post(reverse("stays:reserve", args=[self.s.pk]),
                             {"check_in": ci, "check_out": ci + timedelta(days=2), "guests": 2})
        b = Booking.objects.get()
        self.assertRedirects(r, reverse("stays:checkout", args=[b.pk]))
        page = self.client.get(reverse("stays:booking", args=[b.pk])).content.decode()
        self.assertNotIn("Plot 2", page)
