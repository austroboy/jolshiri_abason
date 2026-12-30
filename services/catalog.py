"""The service catalogue: groups with their own colour and icon, and every category with its Bangla name,
search words and request fee. `install()` adds what is missing and never changes what staff have edited."""
from decimal import Decimal

from django.utils.translation import gettext_lazy as _

# code: (label, colour, icon, one line about it). The order here is the order on the services page.
GROUPS = {
    "education": (_("Tuition and learning"), "#4C5FD5", "book", _("Home tutors, coaching, languages, music and art")),
    "religious": (_("Quran and Islamic learning"), "#0E7C4A", "moon", _("Quran reading, Hifz, Arabic and milad")),
    "domestic": (_("Household help"), "#F76707", "users", _("Bua, cook, nanny, elderly care and driver")),
    "security": (_("Security and staffing"), "#1F3A68", "shield", _("Darwan, lift operators and building cleaners from agencies")),
    "health": (_("Health at home"), "#D6336C", "heart", _("Nurse, physiotherapy, doctor visits and tests")),
    "electrical": (_("Electrical"), "#E8A202", "bolt", _("Wiring, lights, IPS, generator and solar")),
    "sanitary": (_("Sanitary and plumbing"), "#1C7ED6", "drop", _("Leaks, pumps, tanks and bathroom fittings")),
    "appliance": (_("Appliance"), "#0CA678", "plug", _("AC, fridge, washing machine, gas stove and lift")),
    "building": (_("Building work"), "#9A3412", "hammer", _("Masonry, tiles, paint, waterproofing and carpentry")),
    "home": (_("Home care"), "#66A80F", "leaf", _("Cleaning, pest control, shifting, garden and pets")),
    "tech": (_("IT and internet"), "#1098AD", "wifi", _("Internet line, computer, mobile and smart home")),
    "personal": (_("Beauty and tailoring"), "#AE3EC9", "scissors", _("Parlour at home, grooming, tailor and mehedi")),
    "events": (_("Events and food"), "#7048E8", "cake", _("Catering, decoration, photography and tiffin")),
    "vehicle": (_("Car and transport"), "#8C5A3C", "car", _("Car wash, mechanic, rent-a-car and courier")),
    "pro": (_("Professional help"), "#343A40", "briefcase", _("Property lawyer, architect, interior and tax")),
    "management": (_("Building management"), "#5F6B7A", "building", _("Caretakers and yearly maintenance contracts")),
}

# group: [(name, Bangla name, request fee, search words, staffing board?)]
CATALOG = {
    "education": [
        ("Home tutor (Class 1 to 8)", "গৃহশিক্ষক (১ম থেকে ৮ম শ্রেণি)", 150, "tutor teacher master shikkhok sir madam tuition", False),
        ("Home tutor (SSC and HSC)", "গৃহশিক্ষক (এসএসসি ও এইচএসসি)", 200, "tutor ssc hsc science math physics chemistry", False),
        ("English medium tutor (O and A level)", "ইংলিশ মিডিয়াম টিউটর (ও ও এ লেভেল)", 250, "o level a level cambridge edexcel", False),
        ("Admission coaching", "ভর্তি কোচিং", 200, "university medical buet admission", False),
        ("Spoken English and IELTS", "স্পোকেন ইংলিশ ও আইইএলটিএস", 150, "ielts english speaking", False),
        ("Computer and coding lessons", "কম্পিউটার ও কোডিং শিক্ষা", 150, "computer coding programming office", False),
        ("Music lessons", "গান ও বাদ্যযন্ত্র শিক্ষা", 150, "music gaan guitar harmonium tabla", False),
        ("Drawing and art", "আঁকা ও শিল্পকলা", 100, "drawing art painting aka", False),
    ],
    "religious": [
        ("Quran reading (Nazera)", "কুরআন শিক্ষা (নাজেরা)", 100, "quran koran huzur hujur arabic porano nazera", False),
        ("Hifz teacher", "হিফজ শিক্ষক", 150, "hifz hafez hafiz quran mukhosto", False),
        ("Arabic language", "আরবি ভাষা", 100, "arabic arbi", False),
        ("Islamic studies for children", "শিশুদের ইসলামি শিক্ষা", 100, "islamic namaz dua kids", False),
        ("Imam for milad and dua", "মিলাদ ও দোয়ার জন্য ইমাম", 100, "milad dua mahfil imam huzur", False),
    ],
    "domestic": [
        ("Housemaid (bua)", "গৃহকর্মী (বুয়া)", 150, "bua maid kajer lok khala housemaid", True),
        ("Cook", "রাঁধুনি", 150, "cook bawarchi radhuni ranna", True),
        ("Babysitter and nanny", "বেবিসিটার ও আয়া", 200, "baby nanny aya child care", True),
        ("Elderly care attendant", "বয়স্ক সেবাকর্মী", 200, "elderly patient attendant care giver", True),
        ("Driver", "ড্রাইভার", 200, "driver gari chalok", True),
        ("Laundry and ironing", "লন্ড্রি ও ইস্ত্রি", 100, "laundry iron dhobi kapor", False),
    ],
    "security": [
        ("Security guard (darwan)", "নিরাপত্তা প্রহরী (দারোয়ান)", 300, "darwan daroan guard security nirapotta prohori", True),
        ("Lift operator", "লিফট অপারেটর", 250, "lift operator", True),
        ("Building cleaner", "ভবন পরিচ্ছন্নতাকর্মী", 200, "cleaner sweeper building", True),
        ("Gardener (mali)", "মালি", 150, "mali gardener", True),
    ],
    "health": [
        ("Nurse at home", "বাসায় নার্স", 300, "nurse sister patient", True),
        ("Physiotherapy at home", "বাসায় ফিজিওথেরাপি", 300, "physio physiotherapy", False),
        ("Doctor home visit", "ডাক্তারের বাসায় আসা", 400, "doctor daktar visit", False),
        ("Sample collection for tests", "পরীক্ষার নমুনা সংগ্রহ", 150, "blood test sample lab diagnostic", False),
    ],
    "electrical": [
        ("Wiring and switches", "ওয়্যারিং ও সুইচ", 200, "electrician mistri wiring current bijli", False),
        ("Lights and fans", "লাইট ও ফ্যান", 150, "light fan", False),
        ("Generator and IPS", "জেনারেটর ও আইপিএস", 300, "ips ups generator battery", False),
        ("Solar", "সোলার", 300, "solar panel", False),
        ("CCTV and intercom", "সিসিটিভি ও ইন্টারকম", 250, "cctv camera intercom", False),
    ],
    "sanitary": [
        ("Pipe and leak repair", "পাইপ ও লিক মেরামত", 200, "plumber mistri leak pipe pani", False),
        ("Water pump", "পানির পাম্প", 250, "pump motor", False),
        ("Tank cleaning", "ট্যাংক পরিষ্কার", 200, "tank", False),
        ("Bathroom fittings", "বাথরুম ফিটিংস", 150, "commode basin shower", False),
        ("Water filter", "পানির ফিল্টার", 150, "filter purifier", False),
    ],
    "appliance": [
        ("Air conditioner", "এয়ার কন্ডিশনার", 250, "ac air condition servicing gas", False),
        ("Refrigerator", "ফ্রিজ", 200, "fridge refrigerator", False),
        ("Washing machine", "ওয়াশিং মেশিন", 200, "washing machine", False),
        ("Gas stove", "গ্যাসের চুলা", 150, "gas stove chula burner", False),
        ("Lift service", "লিফট সার্ভিস", 400, "lift elevator", False),
    ],
    "building": [
        ("Masonry and tiles", "রাজমিস্ত্রি ও টাইলস", 250, "raj mistri tiles masonry", False),
        ("Painting", "রং", 250, "paint rong", False),
        ("Waterproofing", "ওয়াটারপ্রুফিং", 300, "waterproof seepage dampness", False),
        ("Carpentry", "কাঠমিস্ত্রি", 200, "carpenter kath mistri furniture door", False),
        ("Glass and grille", "গ্লাস ও গ্রিল", 200, "glass grill thai aluminium", False),
    ],
    "home": [
        ("Cleaning", "ঘর পরিষ্কার", 150, "cleaning deep clean", False),
        ("Pest control", "পোকামাকড় দমন", 200, "pest cockroach termite mosha", False),
        ("Moving and shifting", "বাসা বদল", 250, "shifting moving basa bodol truck", False),
        ("Gardening", "বাগান", 150, "garden roof garden plants", False),
        ("Waste removal", "ময়লা অপসারণ", 100, "waste garbage moyla", False),
        ("Pet care", "পোষা প্রাণীর যত্ন", 150, "pet cat dog vet", False),
    ],
    "tech": [
        ("Internet connection", "ইন্টারনেট সংযোগ", 100, "internet wifi isp broadband net line", False),
        ("Computer and laptop repair", "কম্পিউটার ও ল্যাপটপ মেরামত", 150, "computer laptop pc repair", False),
        ("Mobile phone repair", "মোবাইল ফোন মেরামত", 100, "mobile phone screen", False),
        ("Smart home setup", "স্মার্ট হোম সেটআপ", 200, "smart home alexa lock", False),
    ],
    "personal": [
        ("Beauty parlour at home", "বাসায় বিউটি পার্লার", 150, "parlour beauty facial makeup", False),
        ("Men's grooming at home", "বাসায় পুরুষদের গ্রুমিং", 100, "salon haircut barber napit", False),
        ("Tailor", "দর্জি", 100, "tailor dorji", False),
        ("Mehedi artist", "মেহেদি শিল্পী", 100, "mehedi henna", False),
    ],
    "events": [
        ("Catering", "ক্যাটারিং", 250, "catering food biye party", False),
        ("Event decoration", "অনুষ্ঠান সাজসজ্জা", 250, "decoration decor birthday wedding", False),
        ("Photography and video", "ছবি ও ভিডিও", 200, "photo video photographer", False),
        ("Home-cooked tiffin", "ঘরের রান্না টিফিন", 100, "tiffin lunch box home food", False),
    ],
    "vehicle": [
        ("Car wash at home", "বাসায় গাড়ি ধোয়া", 100, "car wash", False),
        ("Car mechanic", "গাড়ির মিস্ত্রি", 200, "mechanic car repair", False),
        ("Rent-a-car", "রেন্ট-এ-কার", 150, "rent a car microbus", False),
        ("Courier and parcel", "কুরিয়ার ও পার্সেল", 100, "courier parcel delivery", False),
    ],
    "pro": [
        ("Property lawyer", "প্রপার্টি আইনজীবী", 400, "lawyer ukil advocate deed namjari", False),
        ("Architect", "স্থপতি", 400, "architect design plan naksha", False),
        ("Interior design", "ইন্টেরিয়র ডিজাইন", 300, "interior design", False),
        ("Tax and accounts", "কর ও হিসাব", 300, "tax return income tax accounts", False),
    ],
    "management": [
        ("Caretaker and guard", "কেয়ারটেকার ও প্রহরী", 300, "caretaker", True),
        ("Lift and generator maintenance contract", "লিফট ও জেনারেটর রক্ষণাবেক্ষণ চুক্তি", 400, "amc maintenance contract", False),
    ],
}


def meta(group):
    label, colour, icon, about = GROUPS.get(group, (group, "#5F6B7A", "wrench", ""))
    return {"code": group, "label": label, "colour": colour, "icon": icon, "about": about}


def install():
    """Add the missing categories (safe to run on every deploy)."""
    from .models import ServiceCategory
    added = 0
    for group, rows in CATALOG.items():
        for i, (name, bn, fee, words, staffing) in enumerate(rows):
            c, created = ServiceCategory.objects.get_or_create(name=name, defaults={
                "group": group, "name_bn": bn, "keywords": words, "staffing": staffing, "order": i,
                "request_fee": Decimal(fee), "emergency_fee": Decimal(fee * 3)})
            added += created
            if not created and not c.name_bn:  # categories made before Bangla names existed
                c.name_bn, c.keywords = bn, c.keywords or words
                c.save(update_fields=["name_bn", "keywords"])
    return added
