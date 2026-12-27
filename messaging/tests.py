import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from messaging import services
from messaging.models import Block, Conversation, Message, Report
from verification.models import DocumentAccessLog

User = get_user_model()
N = [0]


def member(kind="visitor", paid=True):
    N[0] += 1
    u = User.objects.create_user(f"m{N[0]}@x.com", f"0191111{N[0]:04d}", "Pass@12345", full_name=f"Member {N[0]}",
                                 email_verified=True, mobile_verified=True)
    p = Profile.objects.create(user=u, kind=kind, display_name=u.full_name, is_verified=True,
                               status="active" if paid else "payment_pending",
                               valid_until=timezone.now() + timedelta(days=30) if paid else None)
    return u, p


@override_settings(PRIVATE_MEDIA_ROOT="/tmp/jtest_private")
class MessagingTests(TestCase):
    def setUp(self):
        self.au, self.a = member("visitor")
        self.bu, self.b = member("owner")

    def as_(self, u, p):
        self.client.force_login(u)
        s = self.client.session
        s["active_profile_id"] = p.pk
        s.save()

    def chat(self):
        self.as_(self.au, self.a)
        self.client.get(reverse("messaging:start", args=[self.b.pk]))
        return Conversation.objects.get()

    def test_unpaid_cannot_start(self):
        cu, c = member("visitor", paid=False)
        self.as_(cu, c)
        self.client.get(reverse("messaging:start", args=[self.b.pk]))
        self.assertFalse(Conversation.objects.exists())

    def test_send_poll_and_ticks(self):
        conv = self.chat()
        r = self.client.post(reverse("messaging:send", args=[conv.pk]), {"text": "Hello there"},
                             HTTP_X_REQUESTED_WITH="fetch")
        mid = r.json()["id"]
        msg = Message.objects.get(pk=mid)
        self.assertEqual(services.tick(msg, conv.member(self.b)), "sent")
        self.as_(self.bu, self.b)
        d = self.client.get(reverse("messaging:poll", args=[conv.pk]) + "?after=0").json()
        self.assertEqual(len(d["messages"]), 1)
        conv.refresh_from_db()
        self.assertEqual(services.tick(msg, conv.member(self.b)), "read")

    def test_text_is_encrypted_at_rest(self):
        conv = self.chat()
        self.client.post(reverse("messaging:send", args=[conv.pk]), {"text": "secret plot number 42"})
        raw = Message.objects.values_list("body_enc", flat=True).get()
        self.assertNotIn("secret", raw)
        self.assertEqual(Message.objects.get().body, "secret plot number 42")

    def test_no_call_buttons_anywhere(self):
        conv = self.chat()
        html = self.client.get(reverse("messaging:thread", args=[conv.pk])).content.decode().lower()
        self.assertNotIn("tel:", html)
        self.assertNotRegex(html, r">\s*(voice|video|audio)?\s*call\s*<")
        self.assertNotIn("video: true", open("static/js/chat.js").read())

    def test_block(self):
        conv = self.chat()
        self.as_(self.bu, self.b)
        self.client.post(reverse("messaging:conv_action", args=[conv.pk]), {"action": "block"})
        self.as_(self.au, self.a)
        self.client.post(reverse("messaging:send", args=[conv.pk]), {"text": "hi"})
        self.assertFalse(Message.objects.exists())

    def test_other_member_cannot_read(self):
        conv = self.chat()
        cu, c = member()
        self.as_(cu, c)
        self.assertEqual(self.client.get(reverse("messaging:thread", args=[conv.pk])).status_code, 404)

    def test_off_platform_warning(self):
        conv = self.chat()
        self.client.post(reverse("messaging:send", args=[conv.pk]), {"text": "Please send advance money by bKash"})
        self.assertTrue(Message.objects.get().off_platform_warning)

    def test_delete_for_everyone_window(self):
        conv = self.chat()
        self.client.post(reverse("messaging:send", args=[conv.pk]), {"text": "oops"})
        m = Message.objects.get()
        Message.objects.filter(pk=m.pk).update(created_at=timezone.now() - timedelta(hours=2))
        self.client.post(reverse("messaging:message_action", args=[m.pk]), {"action": "delete_all"})
        self.assertFalse(Message.objects.get().deleted_for_all)

    def test_daily_new_chat_limit(self):
        from django.conf import settings
        self.as_(self.au, self.a)
        for _i in range(settings.MESSAGING["NEW_CHATS_PER_DAY"] + 2):
            _u, p = member("owner")
            self.client.get(reverse("messaging:start", args=[p.pk]))
        self.assertEqual(Conversation.objects.count(), settings.MESSAGING["NEW_CHATS_PER_DAY"])

    def test_attachment_private(self):
        conv = self.chat()
        self.client.post(reverse("messaging:send", args=[conv.pk]),
                         {"file": SimpleUploadedFile("deed.pdf", b"%PDF-1.4", content_type="application/pdf")})
        m = Message.objects.get()
        self.assertEqual(m.kind, "file")
        self.assertEqual(self.client.get(reverse("messaging:attachment", args=[m.pk])).status_code, 200)
        cu, c = member()
        self.as_(cu, c)
        self.assertEqual(self.client.get(reverse("messaging:attachment", args=[m.pk])).status_code, 404)

    def test_blocked_file_type(self):
        conv = self.chat()
        self.client.post(reverse("messaging:send", args=[conv.pk]),
                         {"file": SimpleUploadedFile("x.exe", b"MZ", content_type="application/octet-stream")})
        self.assertFalse(Message.objects.exists())

    def test_staff_reads_only_through_report_and_is_logged(self):
        conv = self.chat()
        self.client.post(reverse("messaging:send", args=[conv.pk]), {"text": "hello"})
        self.client.post(reverse("messaging:conv_action", args=[conv.pk]), {"action": "report", "reason": "spam"})
        r = Report.objects.get()
        staff = User.objects.create_user("s@x.com", "01999999999", "Pass@12345", full_name="Staff", is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename="review_message_reports"))
        self.client.force_login(staff)
        page = self.client.get(reverse("messaging:report", args=[r.pk])).content.decode()
        self.assertNotIn("hello", page)
        page = self.client.get(reverse("messaging:report", args=[r.pk]) + "?open=check+spam").content.decode()
        self.assertIn("hello", page)
        self.assertTrue(DocumentAccessLog.objects.filter(user=staff).exists())

    def test_away_reply(self):
        p = services.pref(self.b)
        p.away_enabled = True
        p.save()
        conv = self.chat()
        services.send(conv, self.a, "hi")
        self.assertTrue(Message.objects.filter(is_auto=True, sender=self.b).exists())
