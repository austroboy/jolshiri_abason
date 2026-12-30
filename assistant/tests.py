import json
import urllib.error
from io import BytesIO
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings

from . import gemini
from .models import CachedAnswer, Message
from .retrieval import detect_lang, search_intent

FAKE = {"candidates": [{"content": {"parts": [{"text": "Answer from Gemini."}]}}]}


def ask(client, text, conv=None):
    r = client.post("/assistant/ask/", json.dumps({"message": text, "conversation": conv}), content_type="application/json")
    assert r.status_code == 200, r.content
    return r.json()


class LanguageTests(TestCase):
    def test_detect(self):
        self.assertEqual(detect_lang("ফি কত টাকা?"), "bn")
        self.assertEqual(detect_lang("fee koto taka?"), "banglish")
        self.assertEqual(detect_lang("ami flat kinte chai"), "banglish")
        self.assertEqual(detect_lang("How do I register?"), "en")

    def test_search_intent(self):
        w = search_intent("সেক্টর ৭-এ ৩ বেডের ফ্ল্যাট ২ কোটির মধ্যে দেখাও")
        self.assertEqual((w["what"], w["kind"], w["sector"], w["bedrooms"]), ("property", "flat", 7, 3))
        self.assertEqual(int(w["max_price"]), 20000000)
        self.assertIsNone(search_intent("How do I post my plot?"))
        self.assertEqual(search_intent("AC nosto, mistri lagbe")["categories"], ["Air conditioner"])


@override_settings(GEMINI_API_KEYS="", ASSISTANT_GUEST_PER_HOUR=5)
class LocalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_live", stdout=open("/dev/null", "w"))

    def setUp(self):
        cache.clear()

    def test_answers_without_gemini(self):
        d = ask(self.client, "hi")
        self.assertIn("Jolshiri One", d["reply"]["text"])
        d = ask(self.client, "fee koto?", d["conversation"])
        self.assertIn("৳3,000", d["reply"]["text"])  # live plan figures
        self.assertEqual(d["reply"]["source"], "local")
        d = ask(self.client, "কীভাবে নিবন্ধন করব?", d["conversation"])
        self.assertIn("নিবন্ধন", d["reply"]["text"])
        self.assertIn("/accounts/register/", d["reply"]["text"])

    def test_guest_hourly_limit(self):
        for _i in range(5):
            ask(self.client, "fee koto?")
        self.assertEqual(ask(self.client, "fee koto?")["reply"]["source"], "limit")

    def test_history_and_feedback_are_private(self):
        d = ask(self.client, "hello")
        mid = d["reply"]["id"]
        r = self.client.post("/assistant/feedback/", json.dumps({"id": mid, "value": 1}), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Message.objects.get(pk=mid).feedback, 1)
        other = self.client_class()
        r = other.post("/assistant/feedback/", json.dumps({"id": mid, "value": -1}), content_type="application/json")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(other.get(f"/assistant/history/?conversation={d['conversation']}").json()["messages"], [])

    def test_widget_on_pages(self):
        r = self.client.get("/")
        self.assertContains(r, 'id="jo"')
        self.assertContains(self.client.get("/assistant/"), "jo-embedded")


@override_settings(GEMINI_API_KEYS="k1,k2", GEMINI_MODELS="m1", GEMINI_RPM=2, ASSISTANT_WAIT_SECONDS=0,
                   ASSISTANT_LOCAL_FIRST_AT=1.1)
class GeminiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_live", stdout=open("/dev/null", "w"))

    def setUp(self):
        cache.clear()

    def test_answer_is_saved_and_reused(self):
        with mock.patch.object(gemini, "_post", return_value=FAKE) as post:
            d = ask(self.client, "What can I do on this platform?")
            self.assertEqual(d["reply"]["source"], "gemini")
            d = ask(self.client, "what can i do on this platform")
            self.assertEqual(d["reply"]["source"], "cache")
            self.assertEqual(post.call_count, 1)
        self.assertEqual(CachedAnswer.objects.get().hits, 1)

    def test_limits_per_minute_then_guide(self):
        with mock.patch.object(gemini, "_post", return_value=FAKE) as post:
            sources = [ask(self.client, f"question number {i} about the platform")["reply"]["source"] for i in range(6)]
        self.assertEqual(post.call_count, 4)  # 2 keys x 2 per minute
        self.assertEqual(sources[:4], ["gemini"] * 4)
        self.assertEqual(sources[4:], ["busy", "busy"])

    def test_429_cools_down_and_falls_back(self):
        err = urllib.error.HTTPError("u", 429, "quota", {}, BytesIO(b'{"error":{"details":[{"retryDelay":"30s"}]}}'))
        with mock.patch.object(gemini, "_post", side_effect=err):
            d = ask(self.client, "Tell me about stays on the platform")
        self.assertEqual(d["reply"]["source"], "busy")
        self.assertTrue(cache.get("as:mcool:0:m1") or cache.get("as:mcool:1:m1"))

    def test_prompt_has_no_private_details(self):
        call_command("seed_demo", history_months=1, stdout=open("/dev/null", "w"))
        self.client.login(username="owner@demo.local", password="Demo@12345")
        with mock.patch.object(gemini, "_post", return_value=FAKE) as post:
            ask(self.client, "What is happening with my properties?")
        body = post.call_args[0][2]
        system = body["systemInstruction"]["parts"][0]["text"]
        self.assertIn("MEMBER CONTEXT", system)
        self.assertIn("Their properties", system)
        self.assertNotIn("owner@demo.local", system)
        self.assertNotIn("01711111111", system)


class TutorJoinTests(TestCase):
    def test_tuition_question_finds_the_join_guide(self):
        from assistant.engine import build_prompt
        from assistant.retrieval import search_intent, topics_for
        q = "Kibhabe tution er account korbo? Ami porate chai"
        topics, _score = topics_for(q, "guest")
        self.assertEqual(topics[0]["key"], "provider_join")
        self.assertIsNone(search_intent(q))
        prompt = build_prompt("guest", [], topics, [], None)
        self.assertIn("Individual", prompt)
        self.assertIn("no trade licence", prompt)
