from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from payments import services as pay
from payments.models import Payment, Plan
from verification.models import DocumentAccessLog, DocumentType, VerificationRequest

User = get_user_model()


@override_settings(PRIVATE_MEDIA_ROOT="/tmp/jtest_private")
class VerificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("d@x.com", "01811111111", "Pass@12345", full_name="Dev",
                                             email_verified=True, mobile_verified=True)
        self.profile = Profile.objects.create(user=self.user, kind="developer", display_name="Dev",
                                              company_name="Dev Ltd", trade_licence_no="T1")
        self.plan = Plan.objects.create(kind="developer", name="Year", registration_fee=Decimal("10000"),
                                        renewal_fee=Decimal("8000"), refund_on_rejection="less_charge")
        self.doc = DocumentType.objects.create(name="Trade licence", kinds="developer", required=True)
        p = pay.create_payment(profile=self.profile, purpose="registration", amount=Decimal("10000"), plan=self.plan,
                               description="reg")
        pay.complete_without_gateway(p, method="Card")
        Payment.objects.filter(pk=p.pk).update(store_amount=Decimal("9750"))
        self.profile.refresh_from_db()
        self.officer = User.objects.create_user("o@x.com", "01811111199", "Pass@12345", full_name="Officer", is_staff=True)
        for c in ("decide_verification", "view_identity_documents"):
            self.officer.user_permissions.add(Permission.objects.get(codename=c))
        self.client.force_login(self.user)
        s = self.client.session
        s["active_profile_id"] = self.profile.pk
        s.save()

    def upload_and_submit(self):
        self.client.post(reverse("verification:mine"), {
            "doc_type": self.doc.pk, "file": SimpleUploadedFile("t.pdf", b"%PDF-1.4", content_type="application/pdf")})
        self.client.post(reverse("verification:submit"))
        return VerificationRequest.objects.get(profile=self.profile)

    def test_submit_needs_required_documents(self):
        self.client.post(reverse("verification:submit"))
        self.assertEqual(VerificationRequest.objects.get().status, "draft")
        req = self.upload_and_submit()
        self.assertEqual(req.status, "submitted")

    def test_approve_opens_account(self):
        self.assertEqual(self.profile.status, Profile.Status.UNDER_REVIEW)
        req = self.upload_and_submit()
        self.client.force_login(self.officer)
        self.client.post(reverse("verification:review", args=[req.pk]), {"decision": "approve", "message": ""})
        self.profile.refresh_from_db()
        self.assertTrue(self.profile.is_verified)
        self.assertTrue(self.profile.is_paid_active)

    def test_reject_refunds_less_charge_and_allows_new_registration(self):
        req = self.upload_and_submit()
        self.client.force_login(self.officer)
        self.client.post(reverse("verification:review", args=[req.pk]), {"decision": "reject", "message": "Licence expired"})
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, Profile.Status.PAYMENT_PENDING)
        payment = Payment.objects.get()
        self.assertEqual(payment.refunds.get().amount, Decimal("9750.00"))
        self.assertEqual(pay.purpose_for(self.profile), Payment.Purpose.REGISTRATION)

    def test_document_access_is_logged_and_restricted(self):
        req = self.upload_and_submit()
        d = req.documents.get()
        other = User.objects.create_user("z@x.com", "01811111177", "Pass@12345", full_name="Z")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("verification:document", args=[d.pk])).status_code, 404)
        self.client.force_login(self.officer)
        self.assertEqual(self.client.get(reverse("verification:document", args=[d.pk])).status_code, 200)
        self.assertEqual(DocumentAccessLog.objects.filter(user=self.officer).count(), 1)
