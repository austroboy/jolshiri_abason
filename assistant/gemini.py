"""Small Gemini REST client built for the free tier.

The free tier allows only a few requests per minute *per Google Cloud project* (extra keys in the same project
add nothing), so this client:
  * spreads calls over every key in GEMINI_API_KEYS (use keys from different projects to add capacity),
  * counts requests per key per minute and per day in the shared cache and never goes over the set limits,
  * cools a key down when Google answers 429 and uses the next key or model,
  * lets only a few calls run at once so the website's own pages stay fast.
"""
import json
import logging
import time
import urllib.error
import urllib.request

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

log = logging.getLogger("assistant")
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class Busy(Exception):
    """No key has room right now."""


class Failed(Exception):
    pass


def keys():
    raw = getattr(settings, "GEMINI_API_KEYS", "") or ""
    return [k.strip() for k in raw.replace(";", ",").split(",") if k.strip()]


def models():
    raw = getattr(settings, "GEMINI_MODELS", "") or "gemini-3.5-flash-lite"
    return [m.strip() for m in raw.split(",") if m.strip()]


def enabled():
    return bool(keys())


def _incr(key, ttl):
    if cache.add(key, 1, ttl):
        return 1
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, ttl)
        return 1


def _take_slot():
    """Reserve one request on the first key that has room; returns its index or None."""
    now = timezone.now()
    minute, day = now.strftime("%Y%m%d%H%M"), now.strftime("%Y%m%d")
    rpm, rpd = settings.GEMINI_RPM, settings.GEMINI_RPD
    order = list(range(len(keys())))
    start = _incr("as:rr", 3600) % max(1, len(order))  # round robin
    for i in order[start:] + order[:start]:
        if cache.get(f"as:cool:{i}"):
            continue
        if (cache.get(f"as:rpd:{i}:{day}") or 0) >= rpd:
            continue
        n = _incr(f"as:rpm:{i}:{minute}", 75)
        if n > rpm:
            continue
        _incr(f"as:rpd:{i}:{day}", 26 * 3600)
        return i
    return None


def usage():
    """Share of this minute's allowance already used, 0..1 (for deciding when to answer from the guide)."""
    ks = keys()
    if not ks:
        return 1.0
    minute = timezone.now().strftime("%Y%m%d%H%M")
    used = sum(cache.get(f"as:rpm:{i}:{minute}") or 0 for i in range(len(ks)))
    return min(1.0, used / float(settings.GEMINI_RPM * len(ks)))


class _Inflight:
    def __enter__(self):
        self.n = _incr("as:inflight", 120)
        if self.n > settings.ASSISTANT_MAX_INFLIGHT:
            cache.decr("as:inflight")
            raise Busy("too many at once")
        return self

    def __exit__(self, *exc):
        try:
            cache.decr("as:inflight")
        except ValueError:
            pass


def _post(model, key, body, timeout):
    req = urllib.request.Request(API.format(model=model), data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _retry_after(err_body):
    try:
        for d in json.loads(err_body).get("error", {}).get("details", []):
            if "retryDelay" in d:
                return max(5, min(3600, int(float(str(d["retryDelay"]).rstrip("s")))))
    except Exception:
        pass
    return 60


def generate(system, contents, max_tokens=800, wait=None):
    """Returns (text, model). Raises Busy when every key is full, Failed on other errors."""
    ks = keys()
    if not ks:
        raise Busy("no key")
    wait = settings.ASSISTANT_WAIT_SECONDS if wait is None else wait
    deadline = time.monotonic() + wait
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
            "generationConfig": {"temperature": 0.35, "maxOutputTokens": max_tokens, "topP": 0.9}}
    last = None
    while True:
        idx = _take_slot()
        if idx is None:
            if time.monotonic() >= deadline:
                raise Busy("limits")
            time.sleep(0.6)
            continue
        try:
            with _Inflight():
                for model in models():
                    if cache.get(f"as:mcool:{idx}:{model}"):
                        continue
                    try:
                        data = _post(model, ks[idx], body, settings.GEMINI_TIMEOUT)
                    except urllib.error.HTTPError as e:
                        txt = e.read().decode(errors="ignore")[:2000]
                        if e.code == 429:
                            secs = _retry_after(txt)
                            cache.set(f"as:mcool:{idx}:{model}", 1, secs)
                            log.warning("gemini 429 key %s model %s, cooling %ss", idx, model, secs)
                            last = Busy("429")
                            continue
                        if e.code in (400, 404) and "model" in txt.lower():
                            cache.set(f"as:mcool:{idx}:{model}", 1, 3600)  # model name not available
                            last = Failed(txt[:200])
                            continue
                        if e.code in (401, 403):
                            cache.set(f"as:cool:{idx}", 1, 1800)
                            log.error("gemini key %s refused (%s)", idx, e.code)
                            last = Failed("key refused")
                            break
                        last = Failed(f"http {e.code}")
                        continue
                    except Exception as e:  # timeouts, network
                        last = Failed(str(e)[:200])
                        continue
                    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                    if text:
                        return text, model
                    last = Failed("empty answer")
        except Busy as e:
            last = e
        if time.monotonic() >= deadline:
            raise last if isinstance(last, (Busy, Failed)) else Busy("limits")
        if isinstance(last, Failed) and "key refused" not in str(last):
            raise last
