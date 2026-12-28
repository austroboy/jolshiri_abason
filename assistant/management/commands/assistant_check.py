"""Check that the Gemini key works: one short call per key, printing only the model and a short reply."""
from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand

from assistant import gemini


class Command(BaseCommand):
    help = "Test the Gemini key(s) used by Jolshiri One."

    def handle(self, *args, **opts):
        keys = gemini.keys()
        if not keys:
            self.stdout.write(self.style.WARNING("No GEMINI_API_KEYS in .env: Jolshiri One answers from the platform guide only."))
            return
        self.stdout.write(f"{len(keys)} key(s); models tried in order: {', '.join(gemini.models())}")
        for i, key in enumerate(keys):
            ok = False
            for model in gemini.models():
                body = {"contents": [{"role": "user", "parts": [{"text": "Reply with one short friendly sentence in Bangla."}]}],
                        "generationConfig": {"maxOutputTokens": 60}}
                try:
                    data = gemini._post(model, key, body, settings.GEMINI_TIMEOUT)
                    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                    self.stdout.write(self.style.SUCCESS(f"key {i + 1}: OK with {model}: {text[:80]}"))
                    ok = True
                    break
                except Exception as e:  # report and try the next model
                    detail = getattr(e, "code", "") or str(e)[:80]
                    self.stdout.write(f"key {i + 1}: {model} not usable ({detail})")
            if not ok:
                self.stdout.write(self.style.ERROR(f"key {i + 1}: no model worked. Check the key in Google AI Studio."))
        for k in list(range(len(keys))):
            cache.delete(f"as:cool:{k}")
