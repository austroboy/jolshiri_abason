"""Papers for the three kinds of service provider (shop, company, individual)."""

PROVIDER_DOCS = {"Trade licence": "shop,company", "Shop photograph": "shop", "Technician licence": "shop,company"}
NEW_DOCS = [
    ("Education certificate or reference letter", "service", False, False, "individual",
     "Tutors and teachers: your last degree or a reference from a school, madrasa or employer"),
    ("Police clearance", "service", False, True, "individual,company",
     "Household helpers, nurses and guards: helps families trust you"),
    ("Security service licence", "service", False, True, "company", "Security guard agencies"),
]


def apply(DocumentType):
    for name, types in PROVIDER_DOCS.items():
        DocumentType.objects.filter(name=name, provider_types="").update(provider_types=types)
    last = DocumentType.objects.order_by("-order").values_list("order", flat=True).first() or 0
    for i, (name, kinds, req, exp, types, help_text) in enumerate(NEW_DOCS, start=1):
        DocumentType.objects.get_or_create(name=name, defaults={
            "kinds": kinds, "required": req, "has_expiry": exp, "provider_types": types, "help_text": help_text,
            "order": last + i})
