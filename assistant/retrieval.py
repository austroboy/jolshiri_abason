"""Understanding a question without a language model: language, topics, FAQs and listing searches."""
import hashlib
import re
from decimal import Decimal

from .knowledge import BANGLISH, GREETINGS, THANKS, TOPICS

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
BN_CHARS = re.compile(r"[\u0980-\u09FF]")
LATIN = re.compile(r"[A-Za-z]")


def normalize(text):
    t = (text or "").translate(BN_DIGITS).lower()
    t = re.sub(r"[^\w\u0980-\u09FF\s.]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def detect_lang(text):
    """bn (Bangla script), banglish (Bangla in English letters) or en."""
    bn = len(BN_CHARS.findall(text or ""))
    lat = len(LATIN.findall(text or ""))
    if bn and bn >= lat * 0.6:
        return "bn"
    words = set(normalize(text).split())
    hits = len(words & BANGLISH)
    if hits >= 2 or (hits == 1 and len(words) <= 3 and words & {"ki", "koto", "kivabe", "kibhabe", "kemne", "kothay", "dao"}):
        return "banglish"
    return "en"


def reply_lang(lang):
    """Language for canned answers: Banglish readers get Bangla script."""
    return "bn" if lang in ("bn", "banglish") else "en"


def _knowledge_version():
    """Changes whenever the guide or the instructions change, so old saved answers are not reused."""
    global _KV
    if _KV is None:
        from pathlib import Path
        here = Path(__file__).resolve().parent
        h = hashlib.sha256()
        for name in ("knowledge.py", "engine.py"):
            h.update((here / name).read_bytes())
        _KV = h.hexdigest()[:10]
    return _KV


_KV = None


def cache_key(text, lang, audience):
    return hashlib.sha256(f"{_knowledge_version()}|{lang}|{audience}|{normalize(text)}".encode()).hexdigest()[:64]


def _has(t, word):
    if " " in word or BN_CHARS.search(word):
        return word in t
    if len(word) <= 3:  # "ac" must not match "account"
        return re.search(rf"\b{re.escape(word)}\b", t) is not None
    return re.search(rf"\b{re.escape(word)}", t) is not None


def is_greeting(text):
    t = normalize(text)
    return len(t.split()) <= 5 and any(_has(t, g) for g in GREETINGS)


def is_thanks(text):
    t = normalize(text)
    return len(t.split()) <= 6 and any(_has(t, g) for g in THANKS)


def topics_for(text, audience, limit=3):
    t = normalize(text)
    scored = []
    for topic in TOPICS:
        roles = topic["roles"]
        if roles == ["staff"] and audience != "staff":
            continue
        if roles and audience not in roles and audience not in ("guest", "staff", "member"):
            continue
        score = sum(2 if " " in k else 1 for k in topic["kw"] if _has(t, k))
        if roles and audience in roles:
            score += 0.5 if score else 0
        if score:
            scored.append((score, topic))
    scored.sort(key=lambda x: -x[0])
    return [t for _s, t in scored[:limit]], (scored[0][0] if scored else 0)


def faqs_for(text, audience, limit=3):
    from operations.models import FAQ
    words = {w for w in normalize(text).split() if len(w) > 2}
    if not words:
        return []
    out = []
    for f in FAQ.objects.filter(is_published=True):
        if f.audience not in ("all", audience):
            continue
        q = set(normalize(f.question).split())
        a = set(normalize(f.answer).split())
        s = len(words & q) * 2 + len(words & a) * 0.5
        if s >= 2:
            out.append((s, f))
    out.sort(key=lambda x: -x[0])
    return [f for _s, f in out[:limit]]


# ---------------------------------------------------------------- listing search
KIND_WORDS = {
    "plot": ["plot", "land", "jomi", "জমি", "প্লট"],
    "flat": ["flat", "apartment", "ফ্ল্যাট", "এপার্টমেন্ট", "অ্যাপার্টমেন্ট"],
    "building": ["building", "bhobon", "ভবন", "বিল্ডিং", "bari", "বাড়ি"],
}
STAY_WORDS = ["stay", "night", "book", "thakbo", "থাকব", "স্টে", "রাত", "hotel", "guest house", "weekend", "সপ্তাহান্ত"]
RENT_WORDS = ["rent", "bhara", "vara", "ভাড়া", "to-let", "to let", "tolet", "টু-লেট", "monthly", "mashik", "মাসিক"]
TENDER_WORDS = ["tender", "টেন্ডার", "bid", "বিড", "joint venture", "জয়েন্ট"]
SERVICE_WORDS = ["electrician", "plumber", "mistri", "মিস্ত্রি", "ac ", "air condition", "clean", "পরিষ্কার", "repair", "মেরামত",
                 "cctv", "paint", "shop", "দোকান", "tutor", "teacher", "shikkhok", "শিক্ষক", "টিউটর", "quran", "কুরআন",
                 "hujur", "huzur", "হুজুর", "bua", "বুয়া", "maid", "darwan", "daroan", "দারোয়ান", "guard", "nurse", "নার্স",
                 "driver", "ড্রাইভার", "cook", "বাবুর্চি", "service", "সার্ভিস"]
JOIN_WORDS = ["porate chai", "porabo", "poraite chai", "account korbo", "account khulbo", "service dite", "service dibo",
              "register korbo", "kibhabe join", "how do i join", "offer my", "become a tutor", "tutor hobo", "পড়াতে চাই",
              "পড়াব", "সার্ভিস দিতে", "অ্যাকাউন্ট খুলব"]
WHERE_WORDS = ["where", "kothay", "kotay", "কোথায়", "near", "nearest", "kache", "kachakachi", "কাছে", "কাছাকাছি", "map",
               "ম্যাপ", "location", "lokeshon"]
PLACE_WORDS = {
    "mosque": (["mosque", "masjid", "mosjid", "মসজিদ", "jumma", "জুমা", "namaz", "নামাজ"], True),
    "atm": (["atm", "এটিএম"], True),
    "pharmacy": (["pharmacy", "farmesi", "ফার্মেসি", "oshudh", "osudh", "ওষুধ"], True),
    "bank": (["bank", "ব্যাংক"], False),
    "hospital": (["hospital", "clinic", "হাসপাতাল", "ক্লিনিক", "medical"], False),
    "school": (["school", "college", "স্কুল", "কলেজ", "madrasa", "madrasha", "মাদ্রাসা"], False),
    "market": (["market", "bazar", "বাজার", "মার্কেট", "grocery"], False),
    "police": (["police", "পুলিশ", "thana", "থানা"], False),
    "fire": (["fire service", "ফায়ার"], False),
    "park": (["park", "পার্ক", "lake walk", "playground", "মাঠ"], False),
    "gate": (["gate", "গেট", "ফটক"], False),
    "fuel": (["fuel", "petrol", "cng", "পেট্রোল", "সিএনজি"], False),
    "bus": (["bus", "shuttle", "বাস", "শাটল"], False),
}
SHOW_WORDS = ["show", "find", "search", "list", "dekhao", "dekhan", "দেখাও", "দেখান", "khujo", "খুঁজ", "ache", "আছে", "available",
              "koto", "কত", "under", "moddhe", "মধ্যে", "chai", "চাই", "kinbo", "কিনব", "sale", "bikri", "বিক্রি"]


SERVICE_MAP = [
    (["ac", "air condition", "এসি", "aircon"], ["Air conditioner"]),
    (["fridge", "refrigerator", "ফ্রিজ"], ["Refrigerator"]),
    (["clean", "পরিষ্কার", "porishkar"], ["Cleaning"]),
    (["tank", "ট্যাংক"], ["Tank cleaning"]),
    (["pest", "telapoka", "তেলাপোকা", "ইঁদুর"], ["Pest control"]),
    (["plumber", "pipe", "leak", "পানি", "pani", "lik", "লিক", "পাইপ"], ["Pipe and leak repair", "Bathroom fittings", "Water pump"]),
    (["electric", "electrician", "wiring", "light", "fan", "বিদ্যুৎ", "current", "কারেন্ট", "লাইট", "ফ্যান", "switch"],
     ["Wiring and switches", "Lights and fans"]),
    (["generator", "ips", "জেনারেটর"], ["Generator and IPS"]),
    (["cctv", "camera", "intercom", "ক্যামেরা"], ["CCTV and intercom"]),
    (["solar", "সোলার"], ["Solar"]),
]


STOP = {"sir", "madam", "line", "visit", "test", "plan", "design", "food", "party", "home", "care", "kids", "contract",
        "maintenance", "lock", "door", "service", "repair", "mistri", "phone", "screen", "mobile", "class", "photo", "video", "lunch", "decor", "drawing", "english"}


def _categories(t):
    from services.catalog import CATALOG
    out = []
    for words, cats in SERVICE_MAP:
        if any(_has(t, w) for w in words):
            out += cats
    for rows in CATALOG.values():
        for name, bn, _fee, words, _staff in rows:
            keys = [w for w in words.split() if len(w) >= 3 and w not in STOP]
            if name.lower() in t or (bn and bn in t) or any(_has(t, w) for w in keys):
                if name not in out:
                    out.append(name)
    return out


def place_intent(t):
    kinds = []
    where = any(_has(t, w) for w in WHERE_WORDS)
    for kind, (words, strong) in PLACE_WORDS.items():
        if any(_has(t, w) for w in words) and (strong or where):
            kinds.append(kind)
    return kinds


def search_intent(text):
    """Returns a dict of filters when the question asks to see listings, else None."""
    t = normalize(text)
    want = {}
    code = re.search(r"\bja\s?(plt|bld|flt)\s?0*(\d{1,7})\b", t)
    if code:
        return {"what": "property", "pk": int(code.group(2))}
    for kind, words in KIND_WORDS.items():
        if any(_has(t, w) for w in words):
            want["kind"] = kind
            break
    if any(_has(t, w) for w in JOIN_WORDS):
        return None  # "how do I offer tuition" is about joining, not a search
    places = place_intent(t)
    if places and not want.get("kind"):
        return {"what": "place", "kinds": places}
    if any(_has(t, w) for w in STAY_WORDS):
        want["what"] = "stay"
    elif any(_has(t, w) for w in TENDER_WORDS):
        want["what"] = "tender"
    elif (any(_has(t, w) for w in SERVICE_WORDS) or _categories(t)) and not want.get("kind"):
        want["what"] = "service"
        want["categories"] = _categories(t)
        if any(_has(t, w) for w in ["female", "mohila", "মহিলা", "madam", "apa", "আপা", "lady", "meye", "মেয়ে"]):
            want["female"] = True
    elif want.get("kind") or any(_has(t, w) for w in RENT_WORDS):
        want["what"] = "property"
        if any(_has(t, w) for w in RENT_WORDS):
            want["rent"] = True
            want.setdefault("kind", "flat")
    else:
        return None
    m = re.search(r"(?:sector|সেক্টর)\s*[-:]?\s*(\d{1,2})", t)
    if m:
        want["sector"] = int(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*(crore|koti|কোটি|lakh|lac|lakh|লাখ|lak|k|hajar|hazar|হাজার|thousand)\b", t)
    if m and m.group(2) in ("k", "hajar", "hazar", "হাজার", "thousand"):
        want["max_price"] = Decimal(m.group(1)) * 1000
    elif m:
        n = Decimal(m.group(1))
        want["max_price"] = n * (Decimal("10000000") if m.group(2) in ("crore", "koti", "কোটি") else Decimal("100000"))
    m = re.search(r"(\d)\s*(?:bed|bedroom|br|বেড|বেডরুম|room|rum)", t)
    if m:
        want["bedrooms"] = int(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:katha|কাঠা)", t)
    if m:
        want["katha"] = Decimal(m.group(1))
    m = re.search(r"(\d{1,2})\s*(?:guest|জন|people|person|jon)", t)
    if m:
        want["guests"] = int(m.group(1))
    if want["what"] == "property" and not want.get("rent") and not any(_has(t, w) for w in SHOW_WORDS) and len(want) <= 2:
        # "how do I post a plot?" mentions a plot but is not a search
        if any(_has(t, w) for w in ["post", "sell", "list my", "kivabe", "kibhabe", "how", "কীভাবে", "কিভাবে"]):
            return None
    return want


def run_search(want, limit=5):
    """Public, visible items only. Returns (rows, search_url)."""
    from django.db.models import Count
    from django.urls import reverse
    from django.utils import timezone

    from core.models import Sector
    sector = Sector.objects.filter(order=want["sector"]).first() if want.get("sector") else None
    rows = []
    if want["what"] == "property":
        from listings.models import Property
        qs = Property.objects.visible().select_related("sector")
        if want.get("pk"):
            qs = qs.filter(pk=want["pk"])
        rent = want.get("rent")
        if rent:
            qs = qs.filter(for_rent=True)
        if want.get("kind"):
            qs = qs.filter(kind=want["kind"])
        if sector:
            qs = qs.filter(sector=sector)
        if want.get("max_price"):
            qs = qs.filter(**{("rent_amount" if rent else "asking_price") + "__lte": want["max_price"]})
        if want.get("bedrooms"):
            qs = qs.filter(bedrooms__gte=want["bedrooms"])
        if want.get("katha"):
            qs = qs.filter(size_katha__gte=want["katha"])
        for p in qs.order_by("rent_amount" if rent else "asking_price")[:limit]:
            if rent and p.rent_amount:
                price = f"৳ {int(p.rent_amount):,} / month"
            else:
                price = f"৳ {_crore(p.asking_price)}" if p.asking_price else "price on request"
            bits = [p.get_kind_display(), str(p.sector), p.size_label or "", f"{p.bedrooms} bed" if p.bedrooms else ""]
            rows.append({"title": p.title, "url": p.get_absolute_url(), "facts": ", ".join(b for b in bits if b), "price": price})
        q = {"purpose": "rent" if rent else "", "kind": want.get("kind", ""), "sector": sector.pk if sector else "",
             "max_price": want.get("max_price") or ""}
        if want.get("pk"):
            q = {"q": f"JA-{want['pk']}"}
        url = reverse("listings:search") + "?" + "&".join(f"{k}={v}" for k, v in q.items() if v)
    elif want["what"] == "stay":
        from stays.models import StayListing
        qs = StayListing.objects.filter(status="active", property__sector__stays_enabled=True).select_related("property__sector")
        if sector:
            qs = qs.filter(property__sector=sector)
        if want.get("guests"):
            qs = qs.filter(max_guests__gte=want["guests"])
        if want.get("bedrooms"):
            qs = qs.filter(bedrooms__gte=want["bedrooms"])
        for s in qs.order_by("-rating", "base_price")[:limit]:
            rating = f"★ {s.rating:.1f}" if s.rating else "new"
            rows.append({"title": s.title, "url": s.get_absolute_url(), "price": f"৳ {int(s.base_price):,} / night",
                         "facts": f"{s.property.sector}, {s.max_guests} guests, {s.bedrooms} bedrooms, {rating}"})
        url = reverse("stays:search") + (f"?sector={sector.pk}" if sector else "")
    elif want["what"] == "tender":
        from bidding.models import Tender
        qs = Tender.objects.filter(status="open", closes_at__gt=timezone.now(), invite_only=False)\
            .select_related("property__sector").annotate(n=Count("bids"))
        if sector:
            qs = qs.filter(property__sector=sector)
        for t in qs.order_by("closes_at")[:limit]:
            rows.append({"title": t.title, "url": t.get_absolute_url(), "price": f"closes {t.closes_at:%d %b}",
                         "facts": f"{t.get_kind_display()}, {t.property.sector}, {t.n} bids"})
        url = reverse("bidding:tender_list")
    elif want["what"] == "place":
        from places.models import Place
        for p in Place.objects.filter(is_active=True, kind__in=want["kinds"]).select_related("sector")[:limit + 3]:
            bits = [str(p.meta["label"]), str(p.sector or ""), "open 24 hours" if p.open_24h else p.hours, p.note]
            rows.append({"title": p.label, "url": p.get_absolute_url(), "price": "", "facts": ", ".join(b for b in bits if b)})
        url = reverse("places:map") + (f"?kind={want['kinds'][0]}" if len(want["kinds"]) == 1 else "")
    else:
        from accounts.models import Profile
        from services.models import ServiceCategory
        qs = Profile.objects.filter(kind="service", status__in=["active", "grace"]).select_related("provider_info")
        if want.get("categories"):
            qs = qs.filter(offerings__category__name__in=want["categories"], offerings__is_active=True).distinct()
        if want.get("female"):
            qs = qs.filter(provider_info__gender="female")
        qs = qs.order_by("-provider_info__rating")
        for p in qs[:limit]:
            info = getattr(p, "provider_info", None)
            cats = ", ".join(sorted({o.category.name for o in p.offerings.select_related("category")}))
            bits = [cats, info.qualification if info else "", f"rating {info.rating:.1f}" if info and info.rating else ""]
            rows.append({"title": p.company_name or p.display_name, "url": reverse("services:shop", args=[p.pk]),
                         "price": "", "facts": ", ".join(b for b in bits if b)})
        url = reverse("services:directory")
        if want.get("categories"):
            first = ServiceCategory.objects.filter(name=want["categories"][0]).first()
            if first:
                url += f"?category={first.pk}" + ("&female=1" if want.get("female") else "")
    return rows, url


def _crore(v):
    v = Decimal(v)
    if v >= 10000000:
        return f"{(v / 10000000).quantize(Decimal('0.01')).normalize()} crore"
    return f"{(v / 100000).quantize(Decimal('0.1')).normalize()} lakh"
