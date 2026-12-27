from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Permission
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile, User
from core.notify import notify
from listings.models import Property
from core.models import Sector
from notifications.models import Notification, NotificationSetting
from payments.models import Payment, Plan, Refund
from stays import tests as stay_tests
member = stay_tests.member

from . import logic
from .models import AuditLog, ContentReport, GateLog, GatePass, Page, Ticket


def staff(*codes, email="staff@x.com"):
    u = User.objects.create_user(email, f"019{abs(hash(email)) % 10**8:08d}", "Pass@12345", full_name="Staff Person",
                                 is_staff=True)
    for c in codes:
        u.user_permissions.add(Permission.objects.get(codename=c))
    return User.objects.get(pk=u.pk)


class NotificationTests(TestCase):
    def setUp(self):
        self.u, self.p = member("owner")

    def test_in_app_and_email_preferences(self):
        notify(self.p, "Hello", "Body", "/stays/")
        self.assertEqual(Notification.objects.filter(user=self.u).count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        NotificationSetting.objects.create(user=self.u, email=False)
        notify(self.p, "Hello again", "Body")
        self.assertEqual(len(mail.outbox), 1)
        notify(self.p, "Payment received", "Receipt")  # always e-mailed
        self.assertEqual(len(mail.outbox), 2)

    def test_open_marks_read_and_bell_count(self):
        notify(self.p, "Hello", "Body", "/help/")
        n = Notification.objects.get()
        self.client.force_login(self.u)
        r = self.client.get(reverse("notifications:list"))
        self.assertEqual(r.context["unread_notifications"], 1)
        r = self.client.get(reverse("notifications:open", args=[n.pk]))
        self.assertRedirects(r, "/help/", fetch_redirect_response=False)
        n.refresh_from_db()
        self.assertIsNotNone(n.read_at)

    def test_broadcast_by_audience_and_opt_out(self):
        _u2, v = member("visitor")
        NotificationSetting.objects.create(user=v.user, announcements=False)
        admin = staff()
        self.assertEqual(logic.broadcast("Road work", "Gate 2 closed", "owner", admin), 1)
        self.assertEqual(Notification.objects.filter(is_broadcast=True).count(), 1)
        logic.broadcast("Water", "No water 2-4 pm", "all", admin)
        self.assertEqual(len([m for m in mail.outbox if m.to == [v.user.email]]), 0)
        self.assertTrue(AuditLog.objects.filter(action="broadcast").exists())


class TicketTests(TestCase):
    def setUp(self):
        self.u, self.p = member("owner")
        self.agent = staff("handle_ticket")

    def test_support_flow(self):
        self.client.force_login(self.u)
        s = self.client.session
        s["active_profile_id"] = self.p.pk
        s.save()
        r = self.client.post(reverse("operations:ticket_new"), {"category": "payment", "subject": "Receipt",
                                                                "body": "Wrong name on receipt", "priority": "normal"})
        t = Ticket.objects.get()
        self.assertRedirects(r, t.get_absolute_url())
        self.assertTrue(t.number.startswith("T"))
        logic.reply(t, self.agent, "Please update your name.")
        t.refresh_from_db()
        self.assertEqual((t.status, t.assigned_to), ("waiting", self.agent))
        self.assertIsNotNone(t.first_response_at)
        logic.reply(t, self.agent, "secret", internal=True)
        r = self.client.get(t.get_absolute_url())
        self.assertNotContains(r, "secret")
        self.client.post(t.get_absolute_url(), {"action": "reply", "body": "Done"})
        t.refresh_from_db()
        self.assertEqual(t.status, "open")
        logic.resolve(t, self.agent, "Corrected.")
        self.client.post(t.get_absolute_url(), {"action": "close", "rating": "4"})
        t.refresh_from_db()
        self.assertEqual((t.status, t.satisfaction), ("closed", 4))
        _o, other = member("visitor")
        self.client.force_login(other.user)
        self.assertEqual(self.client.get(t.get_absolute_url()).status_code, 404)


class DisputeTests(TestCase):
    setUp, pay, book = stay_tests.StayTests.setUp, stay_tests.StayTests.pay, stay_tests.StayTests.book

    def test_dispute_with_refund(self):
        b = self.book(timezone.localdate() + timedelta(days=10), nights=2)
        key = f"stays.booking:{b.pk}"
        self.assertIn(key, [k for k, *_r in logic.disputable(self.guest)])
        t = logic.open_ticket(self.guest, kind="dispute", category="stay", subject="AC broken", body="No AC",
                              related_key=key, amount=Decimal("5000"))
        self.assertEqual((t.against, t.payment), (self.host, b.payment))
        self.assertTrue(Notification.objects.filter(user=self.hu, subject__contains="dispute").exists())
        agent = staff("handle_ticket")
        with self.assertRaises(logic.OpsError):
            logic.resolve(t, agent, "Refund one night", Decimal("5000"))
        officer = staff("decide_dispute", email="officer@x.com")
        with self.assertRaises(logic.OpsError):
            logic.resolve(t, officer, "Too much", Decimal("999999"))
        with self.captureOnCommitCallbacks(execute=True):
            logic.resolve(t, officer, "Refund one night", Decimal("5000"))
        r = Refund.objects.get(payment=b.payment)
        self.assertEqual(r.amount, Decimal("5000"))
        with self.assertRaises(logic.OpsError):
            logic.open_ticket(self.guest, kind="dispute", category="stay", subject="x", body="x", related_key="stays.booking:999")

    def test_confirmed_stay_gets_gate_pass_and_cancel_revokes(self):
        b = self.book(timezone.localdate() + timedelta(days=10), nights=2)
        self.assertEqual(b.status, "confirmed")
        gp = GatePass.objects.get(kind="stay")
        self.assertEqual((gp.host, gp.guest_name), (self.host, self.guest.user.full_name))
        b.status = "cancelled_host"
        b.save()
        gp.refresh_from_db()
        self.assertTrue(gp.cancelled)


class ModerationTests(TestCase):
    def setUp(self):
        self.ou, self.owner = member("owner")
        sector = Sector.objects.create(name="Sector 7", order=7)
        self.prop = Property.objects.create(owner=self.owner, kind="flat", title="Flat", sector=sector, road="1",
                                            plot_no="2", size_sqft=1500, status="published")
        self.mod = staff("moderate_content")

    def test_report_and_hide(self):
        _a, r1 = member("visitor")
        _b, r2 = member("visitor")
        with self.assertRaises(logic.OpsError):
            logic.report(self.owner, "listings.property", self.prop.pk, "false")
        rep = logic.report(r1, "listings.property", self.prop.pk, "contact", "phone in text")
        with self.assertRaises(logic.OpsError):
            logic.report(r1, "listings.property", self.prop.pk, "contact")
        logic.report(r2, "listings.property", self.prop.pk, "false")
        logic.moderate(rep, self.mod, "hide", "Remove the phone number")
        self.prop.refresh_from_db()
        self.assertEqual(self.prop.status, "paused")
        self.assertEqual(ContentReport.objects.filter(status="actioned").count(), 2)
        self.assertTrue(Notification.objects.filter(user=self.ou, subject__contains="hidden").exists())
        self.assertEqual(Notification.objects.filter(subject="Thank you for your report").count(), 2)
        self.assertTrue(AuditLog.objects.filter(action="moderate").exists())

    def test_suspend_and_report_view(self):
        _a, r1 = member("visitor")
        self.client.force_login(r1.user)
        s = self.client.session
        s["active_profile_id"] = r1.pk
        s.save()
        url = reverse("operations:report", args=["listings.property", self.prop.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, {"reason": "fraud", "details": ""})
        rep = ContentReport.objects.get()
        logic.moderate(rep, self.mod, "suspend")
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.status, "suspended")
        self.assertEqual(self.client.get(reverse("operations:report", args=["nope.model", 1])).status_code, 404)


class GateTests(TestCase):
    def setUp(self):
        self.u, self.owner = member("owner")
        self.guard = staff("check_gate_pass")

    def make(self, **kw):
        now = timezone.now()
        d = dict(host=self.owner, guest_name="Guest", destination="Sector 7", valid_from=now - timedelta(hours=1),
                 valid_until=now + timedelta(hours=5))
        d.update(kw)
        return GatePass.objects.create(**d)

    def test_checks(self):
        gp = self.make()
        g, ok, _r = logic.gate_check(gp.code.lower(), self.guard)
        self.assertTrue(ok)
        self.assertTrue(Notification.objects.filter(user=self.u, subject__contains="arrived").exists())
        logic.gate_check(gp.code, self.guard, "out")
        _g, ok, reason = logic.gate_check(gp.code, self.guard)
        self.assertFalse(ok)
        self.assertEqual(reason, "Already used")
        self.assertFalse(logic.gate_check("NOPE1234", self.guard)[1])
        self.assertFalse(self.make(valid_until=timezone.now() - timedelta(minutes=1)).verify()[0])
        self.assertFalse(self.make(cancelled=True).verify()[0])
        self.assertTrue(self.make(multi_entry=True).verify()[0])
        self.assertEqual(GateLog.objects.filter(allowed=False).count(), 2)

    def test_owner_makes_pass_and_guest_link_shows_qr(self):
        self.client.force_login(self.u)
        s = self.client.session
        s["active_profile_id"] = self.owner.pk
        s.save()
        r = self.client.post(reverse("operations:passes"), {
            "kind": "visitor", "guest_name": "Karim", "persons": 2, "date": timezone.localdate(), "days": 1,
            "destination": "Sector 7, Road 1"})
        gp = GatePass.objects.get()
        self.assertRedirects(r, reverse("operations:pass_detail", args=[gp.pk]))
        self.client.logout()
        r = self.client.get(gp.get_absolute_url())
        self.assertContains(r, "<svg")
        self.assertContains(r, gp.code)
        self.client.force_login(self.guard)
        r = self.client.get(reverse("operations:gate_check", args=[gp.code]))
        self.assertContains(r, "Karim")
        self.client.force_login(self.u)
        self.assertEqual(self.client.get(reverse("operations:gate_desk")).status_code, 403)


class AuditAndContentTests(TestCase):
    def test_audit_records_fee_change_and_login(self):
        admin = User.objects.create_superuser("a@x.com", "01911111111", "Pass@12345", full_name="Admin")
        plan = Plan.objects.create(kind="owner", name="Year", registration_fee=Decimal("3000"), renewal_fee=Decimal("2500"))
        plan.registration_fee = Decimal("3500")
        plan.save()
        a = AuditLog.objects.filter(model="payments.Plan", action="update").get()
        self.assertEqual(a.changes["registration_fee"], ["3000.00", "3500"])
        self.client.post(reverse("accounts:login"), {"username": "a@x.com", "password": "wrong"})
        self.assertTrue(AuditLog.objects.filter(action="login_failed").exists())
        self.client.force_login(admin)
        r = self.client.get(reverse("operations:audit") + "?format=csv")
        self.assertIn("payments.Plan", r.content.decode())
        self.assertEqual(self.client.get(reverse("operations:dashboard")).status_code, 200)

    def test_page_overrides_built_in_and_text_is_escaped(self):
        Page.objects.create(slug="terms", title="Terms (new)", body="## Rules\n- one\n- **two**\n\n<script>x</script>")
        r = self.client.get(reverse("core:terms"))
        self.assertContains(r, "Terms (new)")
        self.assertContains(r, "<li><b>two</b></li>", html=True)
        self.assertNotContains(r, "<script>x</script>")
        self.assertContains(r, "&lt;script&gt;")
        editor = staff("edit_content")
        self.client.force_login(editor)
        r = self.client.post(reverse("operations:faq_new"), {"question": "Q?", "answer": "A.", "audience": "all",
                                                              "order": 1, "is_published": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertContains(self.client.get(reverse("operations:help")), "Q?")
