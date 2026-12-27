from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from payments import services
from payments.models import Coupon, Membership, Payment, Plan

User = get_user_model()


class Base(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("o@x.com", "01811111111", "Pass@12345", full_name="Owner One",
                                             email_verified=True, mobile_verified=True)
        self.profile = Profile.objects.create(user=self.user, kind="owner", display_name="Owner One")
        self.plan = Plan.objects.create(kind="owner", name="Year", registration_fee=Decimal("3000"),
                                        renewal_fee=Decimal("2500"), validity_days=365, is_default=True)
        self.client.force_login(self.user)
        s = self.client.session
        s["active_profile_id"] = self.profile.pk
        s.save()

    def pay_via_mock(self, action="pay", coupon=""):
        r = self.client.post(reverse("payments:pay_registration"),
                             {"plan": self.plan.pk, "agree": "on", "coupon_code": coupon})
        payment = Payment.objects.latest("created_at")
        if payment.status == Payment.Status.PAID:
            return payment, r
        self.assertRedirects(r, reverse("payments:mock_gateway", args=[payment.tran_id]), fetch_redirect_response=False)
        r = self.client.post(reverse("payments:mock_gateway", args=[payment.tran_id]),
                             {"action": action, "method": "BKASH-BKash"})
        payment.refresh_from_db()
        return payment, r


class PaymentFlowTests(Base):
    def test_registration_opens_review_and_records_charge(self):
        payment, _r = self.pay_via_mock()
        self.assertEqual(payment.status, Payment.Status.PAID)
        self.assertEqual(payment.store_amount, Decimal("2944.50"))  # 1.85 % demo charge
        self.assertEqual(payment.gateway_charge, Decimal("55.50"))
        self.assertTrue(payment.receipt_no)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, Profile.Status.UNDER_REVIEW)
        self.assertEqual(Membership.objects.count(), 1)

    def test_no_review_plan_activates(self):
        self.plan.requires_review = False
        self.plan.save()
        self.pay_via_mock()
        self.profile.refresh_from_db()
        self.assertTrue(self.profile.is_paid_active)

    def test_closed_browser_still_activates(self):
        payment, _r = self.pay_via_mock("pay_close")
        self.assertEqual(payment.status, Payment.Status.PAID)

    def test_repeated_confirmation_is_applied_once(self):
        payment, _r = self.pay_via_mock()
        vid = payment.val_id
        for _ in range(5):
            services.confirm(payment, vid)
            self.client.post(reverse("payments:ipn"), {"tran_id": payment.tran_id, "val_id": vid, "status": "VALID"})
        self.assertEqual(Membership.objects.count(), 1)
        self.assertEqual(Payment.objects.filter(status="paid").count(), 1)

    def test_amount_mismatch_is_held(self):
        p = services.create_payment(profile=self.profile, purpose="registration", amount=Decimal("3000"),
                                    plan=self.plan, description="x")
        res = services.apply_validation(p.pk, {"status": "VALID", "tran_id": p.tran_id, "val_id": "V1",
                                               "amount": "30.00", "store_amount": "29", "currency": "BDT"})
        self.assertEqual(res.status, Payment.Status.RISK_HOLD)
        self.assertFalse(Membership.objects.exists())

    def test_high_risk_is_held(self):
        payment, _r = self.pay_via_mock("risk")
        self.assertEqual(payment.status, Payment.Status.RISK_HOLD)
        self.assertFalse(Membership.objects.exists())

    def test_cancel_and_fail(self):
        payment, _r = self.pay_via_mock("cancel")
        self.assertEqual(payment.status, Payment.Status.CANCELLED)

    def test_full_waiver_skips_gateway(self):
        Coupon.objects.create(code="FREE", discount_type="percent", value=100, reason="test")
        payment, _r = self.pay_via_mock(coupon="free")
        self.assertEqual(payment.status, Payment.Status.PAID)
        self.assertEqual(payment.amount, 0)

    def test_receipt_pdf(self):
        payment, _r = self.pay_via_mock()
        r = self.client.get(reverse("payments:receipt", args=[payment.tran_id]))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))

    def test_other_user_cannot_see_payment(self):
        payment, _r = self.pay_via_mock()
        other = User.objects.create_user("z@x.com", "01811111999", "Pass@12345", full_name="Z")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("payments:result", args=[payment.tran_id])).status_code, 404)

    def test_refund(self):
        payment, _r = self.pay_via_mock()
        services.issue_refund(payment, payment.amount - payment.gateway_charge, "rejected", self.user)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PART_REFUNDED)


class MembershipRuleTests(Base):
    def test_early_renewal_adds_to_end(self):
        self.plan.requires_review = False
        self.plan.save()
        self.pay_via_mock()
        self.profile.refresh_from_db()
        first_end = self.profile.valid_until
        payment, _r = self.pay_via_mock()
        self.assertEqual(payment.purpose, Payment.Purpose.RENEWAL)
        self.assertEqual(payment.amount, Decimal("2500"))
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.valid_until, first_end + timedelta(days=365))

    def test_expiry_moves_to_grace_then_expired(self):
        self.plan.requires_review = False
        self.plan.save()
        self.pay_via_mock()
        self.profile.refresh_from_db()
        self.profile.valid_until = timezone.now() - timedelta(days=2)
        self.profile.save()
        services.refresh_profile_status(self.profile)
        self.assertEqual(self.profile.status, Profile.Status.GRACE)
        self.assertFalse(self.profile.can_message)
        self.profile.valid_until = timezone.now() - timedelta(days=30)
        self.profile.save()
        services.refresh_profile_status(self.profile)
        self.assertEqual(self.profile.status, Profile.Status.EXPIRED)

    def test_price_change_is_logged_and_does_not_touch_old_payment(self):
        payment, _r = self.pay_via_mock()
        self.plan.registration_fee = Decimal("3500")
        self.plan.save()
        self.assertTrue(self.plan.changes.filter(field="registration_fee", new_value="3500.00").exists())
        payment.refresh_from_db()
        self.assertEqual(payment.amount, Decimal("3000"))

    def test_reminder_sent_once(self):
        self.plan.requires_review = False
        self.plan.save()
        self.pay_via_mock()
        self.profile.refresh_from_db()
        self.profile.valid_until = timezone.now() + timedelta(days=7, hours=1)
        self.profile.save()
        self.assertEqual(services.send_renewal_reminders(), 1)
        self.assertEqual(services.send_renewal_reminders(), 0)
