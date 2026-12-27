from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import OTPCode, Profile
from .validators import normalize_mobile

User = get_user_model()


class MobileTests(TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_mobile("01712345678"), "+8801712345678")
        self.assertEqual(normalize_mobile("+8801712345678"), "+8801712345678")
        self.assertEqual(normalize_mobile("+447700900123"), "+447700900123")
        with self.assertRaises(ValidationError):
            normalize_mobile("12345")


class ProfileRulesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a@x.com", "01811111111", "Pass@12345", full_name="A B",
                                             email_verified=True, mobile_verified=True)

    def test_one_profile_per_kind(self):
        Profile.objects.create(user=self.user, kind="owner", display_name="A")
        Profile.objects.create(user=self.user, kind="visitor", display_name="A")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Profile.objects.create(user=self.user, kind="owner", display_name="A again")

    def test_add_duplicate_kind_is_refused_in_ui(self):
        Profile.objects.create(user=self.user, kind="owner", display_name="A")
        self.client.force_login(self.user)
        r = self.client.post(reverse("accounts:add_profile", args=["owner"]), {"display_name": "X"})
        self.assertRedirects(r, reverse("accounts:choose_profile"))
        self.assertEqual(self.user.profiles.filter(kind="owner").count(), 1)

    def test_new_profile_waits_for_payment(self):
        self.client.force_login(self.user)
        self.client.post(reverse("accounts:add_profile", args=["visitor"]), {"display_name": "A B"})
        p = self.user.profiles.get(kind="visitor")
        self.assertEqual(p.status, Profile.Status.PAYMENT_PENDING)
        self.assertFalse(p.can_message)


class FlowTests(TestCase):
    def test_register_verify_login(self):
        r = self.client.post(reverse("accounts:register"), {
            "full_name": "Test User", "email": "t@x.com", "mobile": "01912345678",
            "password1": "Strong#Pass91", "password2": "Strong#Pass91", "accept_terms": "on"})
        self.assertRedirects(r, reverse("accounts:verify"))
        user = User.objects.get(email="t@x.com")
        codes = {p: OTPCode.issue(user, p) for p in ("email", "mobile")}
        r = self.client.post(reverse("accounts:verify"), {"email_code": codes["email"], "mobile_code": codes["mobile"]})
        self.assertRedirects(r, reverse("accounts:choose_profile"))
        user.refresh_from_db()
        self.assertTrue(user.is_verified)
        self.client.logout()
        ok = self.client.login(username="01912345678", password="Strong#Pass91")
        self.assertTrue(ok)

    def test_wrong_code_counts_attempts(self):
        user = User.objects.create_user("c@x.com", "01611111111", "Pass@12345", full_name="C")
        OTPCode.issue(user, "email")
        self.assertFalse(OTPCode.verify_code(user, "email", "000000"))
        for _ in range(5):
            OTPCode.verify_code(user, "email", "999999")
        code = OTPCode.issue(user, "email")
        self.assertTrue(OTPCode.verify_code(user, "email", code))

    def test_switch_profile_belongs_to_user(self):
        a = User.objects.create_user("a@x.com", "01811111111", "Pass@12345", full_name="A",
                                     email_verified=True, mobile_verified=True)
        b = User.objects.create_user("b@x.com", "01811111112", "Pass@12345", full_name="B",
                                     email_verified=True, mobile_verified=True)
        pb = Profile.objects.create(user=b, kind="owner", display_name="B")
        self.client.force_login(a)
        r = self.client.post(reverse("accounts:switch_profile", args=[pb.pk]))
        self.assertEqual(r.status_code, 404)

    def test_pages_render(self):
        for name in ("core:home", "accounts:login", "accounts:register", "core:about", "core:how_it_works"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
