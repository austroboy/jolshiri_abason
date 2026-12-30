"""More owners, listings, stays, tenders and shops, so the demo site looks lived in.

Runs at the end of seed_demo. Safe to run again: it stops if the showcase owners already have listings.
Every account here uses the demo password and the same registration path as a real member.
"""
from datetime import timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.utils import timezone

from accounts.models import Profile
from core.models import Notice, Sector
from listings import services as listing_services
from listings.models import OwnershipDocument, Property

from ._demo_images import photo_set, picture

OWNERS = [
    ("owner2@demo.local", "01766666601", "Tahmina Rahman", "BKASH-BKash", "Sector 3"),
    ("owner3@demo.local", "01766666602", "Anisur Rahman", "VISA-Dutch Bangla", "Sector 9"),
    ("owner4@demo.local", "01766666603", "Shirin Akter", "NAGAD-Nagad", "Sector 14"),
    ("owner5@demo.local", "01766666604", "Mahbub Alam", "MASTER-City Bank", "Sector 16"),
]
GUESTS = [
    ("guest1@demo.local", "01766666611", "Imran Hossain", "BKASH-BKash"),
    ("guest2@demo.local", "01766666612", "Sadia Islam", "VISA-Dutch Bangla"),
    ("guest3@demo.local", "01766666613", "Rafiq Ahmed", "NAGAD-Nagad"),
]
SHOPS = [
    ("service2@demo.local", "01766666621", "Jahid Hasan", "Cool Air AC Service", "TL-RUP-90114",
     [("Air conditioner", "AC servicing and gas refill", 1200, 3500, "item"),
      ("Air conditioner", "AC installation", 3000, 6000, "item"),
      ("Refrigerator", "Fridge repair", 800, 4000, "job")], 9, 6, True),
    ("service3@demo.local", "01766666622", "Nasima Begum", "Neat Home Cleaning", "TL-RUP-90377",
     [("Cleaning", "Deep cleaning of a full flat", 4500, 9000, "job"),
      ("Tank cleaning", "Water tank cleaning", 1500, 3500, "job"),
      ("Pest control", "Pest control treatment", 2500, 6000, "job")], 6, 14, False),
    ("service4@demo.local", "01766666623", "Arif Hossain", "Secure CCTV and Intercom", "TL-RUP-91002",
     [("CCTV and intercom", "4-camera CCTV with recorder", 18000, 32000, "job"),
      ("CCTV and intercom", "Building intercom", 25000, 60000, "job"),
      ("Solar", "Rooftop solar for common areas", 90000, 250000, "job")], 11, 9, True),
]


def listings(s):
    """(owner index, property data, stay data or None)."""
    D = Decimal
    return [
        (0, dict(kind="flat", title="Lake-facing 3-bedroom flat in a new building", sector=s[3], road="7", plot_no="14",
                 floor_no="8", size_sqft=1950, bedrooms=3, bathrooms=3, balconies=2, facing="south", completion="complete",
                 has_lift=True, has_generator=True, parking_spaces=1, gas="line", service_charge=5000, furnished="semi",
                 for_sale=True, asking_price=D("19800000"),
                 description="Eighth-floor flat with a wide balcony over the lake. Handover done in 2025, all papers clear."),
         dict(title="Quiet 2-bedroom stay with a balcony garden", guests=4, bedrooms=2, beds=2, baths=2, price=4500,
              weekend=5500, instant=True)),
        (0, dict(kind="plot", title="3 katha residential plot near the central park", sector=s[3], road="2", plot_no="21",
                 size_katha=D("3"), facing="east", road_width_ft=30, permitted_floors=7, for_sale=True,
                 asking_price=D("24600000"), description="Compact level plot, five minutes' walk from the central park."), None),
        (1, dict(kind="building", title="7-storey family building with rental income", sector=s[9], road="4", plot_no="3",
                 size_katha=D("5"), floors=7, units_per_floor=2, size_sqft=21000, completion="complete", year_built=2023,
                 has_lift=True, has_generator=True, parking_spaces=10, approved_plan=True, occupancy="tenant",
                 for_sale=True, asking_price=D("228000000"),
                 description="Fully rented building with 12 flats and steady monthly income. Lift, generator, CCTV."), None),
        (1, dict(kind="flat", title="Serviced 2-bedroom flat for short stays", sector=s[9], road="4", plot_no="3",
                 floor_no="5", size_sqft=1400, bedrooms=2, bathrooms=2, balconies=1, facing="north", completion="complete",
                 has_lift=True, has_generator=True, parking_spaces=1, gas="line", furnished="full", for_sale=True,
                 asking_price=D("14500000"), description="Furnished and serviced; ideal for families visiting the city."),
         dict(title="Serviced 2-bedroom flat, five minutes from the lake", guests=4, bedrooms=2, beds=3, baths=2,
              price=5200, weekend=6200, instant=True)),
        (1, dict(kind="plot", title="8 katha corner plot for a joint venture", sector=s[9], road="1", plot_no="1",
                 size_katha=D("8"), facing="south_west", is_corner=True, road_width_ft=60, permitted_floors=12,
                 for_developer=True, for_sale=False, soil_test=True,
                 description="Corner plot on the 60 ft avenue. Looking for a reputed developer for a joint venture."), None),
        (2, dict(kind="flat", title="Duplex penthouse with a private roof terrace", sector=s[14], road="9", plot_no="6",
                 floor_no="11", size_sqft=4200, bedrooms=5, bathrooms=5, balconies=4, facing="south", completion="complete",
                 has_lift=True, has_generator=True, parking_spaces=2, gas="line", service_charge=12000, furnished="full",
                 for_sale=True, asking_price=D("68000000"),
                 description="Two floors at the top of the building with a 900 sq ft roof terrace facing the lake."),
         dict(title="Penthouse with roof terrace and lake view", guests=8, bedrooms=4, beds=5, baths=4, price=14500,
              weekend=17500, instant=False)),
        (2, dict(kind="flat", title="Bright 3-bedroom flat on a 40 ft road", sector=s[14], road="9", plot_no="6",
                 floor_no="4", size_sqft=1850, bedrooms=3, bathrooms=3, balconies=2, facing="east", completion="complete",
                 has_lift=True, has_generator=True, parking_spaces=1, gas="line", furnished="unfurnished",
                 for_sale=True, asking_price=D("18900000"), description="Morning sun, cross ventilation and a quiet road."), None),
        (2, dict(kind="plot", title="5 katha plot facing the lake promenade", sector=s[16], road="12", plot_no="9",
                 size_katha=D("5"), facing="north", road_width_ft=40, permitted_floors=9, for_sale=True,
                 for_developer=True, asking_price=D("47500000"),
                 description="Front row to the lake promenade. Open to a sale or a joint venture."), None),
        (3, dict(kind="building", title="10-storey building, two flats left", sector=s[16], road="5", plot_no="12",
                 size_katha=D("6"), floors=10, units_per_floor=2, size_sqft=38000, completion="complete", year_built=2026,
                 has_lift=True, has_generator=True, parking_spaces=20, approved_plan=True, occupancy="vacant",
                 for_sale=True, asking_price=D("365000000"),
                 description="New building with two lifts, a rooftop garden and 20 car parks. Two flats are still unsold."), None),
        (3, dict(kind="flat", title="Family 4-bedroom flat with two car parks", sector=s[16], road="5", plot_no="12",
                 floor_no="7", size_sqft=2450, bedrooms=4, bathrooms=4, balconies=3, facing="south", completion="complete",
                 has_lift=True, has_generator=True, parking_spaces=2, gas="line", furnished="semi", for_sale=True,
                 asking_price=D("26500000"), description="Large living and dining, four bedrooms with attached baths."),
         dict(title="Family flat for a week by the water", guests=7, bedrooms=4, beds=5, baths=4, price=9000,
              weekend=10500, instant=True)),
        (3, dict(kind="plot", title="4 katha plot beside the mosque and school", sector=s[18], road="3", plot_no="17",
                 size_katha=D("4"), facing="east", road_width_ft=30, permitted_floors=7, for_sale=True,
                 asking_price=D("31200000"), description="Close to the sector mosque, school and market."), None),
        (0, dict(kind="flat", title="Studio-style 1-bedroom flat for a couple", sector=s[3], road="7", plot_no="14",
                 floor_no="2", size_sqft=850, bedrooms=1, bathrooms=1, balconies=1, facing="west", completion="complete",
                 has_lift=True, has_generator=True, parking_spaces=0, gas="line", furnished="full", for_sale=True,
                 asking_price=D("7200000"), description="Compact and fully furnished, ideal for a couple."),
         dict(title="Cosy 1-bedroom studio near the lake walk", guests=2, bedrooms=1, beds=1, baths=1, price=3200,
              weekend=3800, instant=True)),
    ]


REVIEWS = [
    (5, "Spotless, quiet and exactly like the photos. The balcony at sunset is the best part."),
    (5, "Easy check-in at the gate and a very helpful host. We will come back for Eid."),
    (4, "Comfortable beds and a good kitchen. The lift was slow in the morning but everything else was great."),
    (5, "Perfect for our family visit. Secure building and the lake walk is five minutes away."),
]


class Showcase:
    def __init__(self, cmd, admin):
        self.cmd, self.admin = cmd, admin

    def run(self):
        owners = [self.cmd.member(e, m, n, ["owner"], meth, sector=sec) for e, m, n, meth, sec in OWNERS]
        owner_profiles = [Profile.objects.get(user=u, kind="owner") for u in owners]
        if owner_profiles[0].properties.exists():
            return
        guests = [Profile.objects.get(user=self.cmd.member(e, m, n, ["visitor"], meth), kind="visitor")
                  for e, m, n, meth in GUESTS]
        sectors = {x.order: x for x in Sector.objects.all()}
        Sector.objects.filter(order__in=[3, 9, 14, 16]).update(stays_enabled=True)
        stays = []
        for i, (oi, data, stay) in enumerate(listings(sectors)):
            prop = Property.objects.create(owner=owner_profiles[oi], **data)
            listing_services.add_photos(prop, photo_set(prop.kind, i + 5))
            doc = OwnershipDocument(property=prop, doc_type="allotment", original_name="allotment.pdf")
            doc.file.save("allotment.pdf", ContentFile(b"%PDF-1.4 demo document"), save=True)
            listing_services.detect_flags(prop)
            prop.flags = [f for f in prop.flags if "photo" not in str(f).lower()]  # demo photos repeat on purpose
            prop.save()
            listing_services.publish(prop, self.admin, "Demo data")
            # spread the posting times over the last few days so the feed reads naturally
            Property.objects.filter(pk=prop.pk).update(published_at=timezone.now() - timedelta(hours=3 + i * 7))
            if stay:
                stays.append(self.stay(prop, stay, i))
        from stays.models import StayListing
        first = StayListing.objects.filter(host__user__email="owner@demo.local").first()
        self.reviews(([first] if first else []) + stays, guests)
        self.tenders(owner_profiles)
        self.shops()
        self.notices()
        self.pending(owner_profiles)
        self.saved()
        self.extras(owner_profiles, guests)

    def stay(self, prop, d, i):
        from stays.models import Amenity, PayoutAccount, StayListing, StayPhoto
        host = prop.owner
        PayoutAccount.objects.get_or_create(profile=host, defaults={
            "method": "bank", "account_name": host.user.full_name, "account_number": f"15012345{i:05d}",
            "bank_name": "Dutch-Bangla Bank", "branch": "Purbachal", "name_checked": True,
            "changed_at": timezone.now() - timedelta(days=20)})
        s = StayListing.objects.create(
            host=host, property=prop, title=d["title"],
            description=prop.description + " Linen, towels, Wi-Fi and a fully equipped kitchen are included. "
                                           "Guests are registered at the gate on arrival.",
            max_guests=d["guests"], bedrooms=d["bedrooms"], beds=d["beds"], bathrooms=d["baths"],
            base_price=Decimal(d["price"]), weekend_price=Decimal(d["weekend"]), weekly_discount=Decimal("10"),
            monthly_discount=Decimal("20"), cleaning_fee=Decimal("1200"), security_deposit=Decimal("5000"),
            min_nights=1, max_nights=30, instant_book=d["instant"], cancellation_policy="moderate", status="active",
            nearby="Lake walk (5 minutes)\nCentral mosque (8 minutes)\nShopping centre (10 minutes)")
        skip = ["Workspace", "Microwave", "First aid kit"][: i % 3]
        s.amenities.set(Amenity.objects.exclude(name__in=skip))
        kinds = ["living", "bedroom", "kitchen", "exterior"]
        kinds = kinds[i % 3:] + kinds[:i % 3]
        for j, kind in enumerate(kinds):
            ph = StayPhoto(listing=s, order=j)
            ph.image.save("s.jpg", ContentFile(picture(kind, i + j).read()), save=False)
            ph.save()
        return s

    def reviews(self, stays, guests):
        from stays import services as stay
        from stays.models import Booking, StayReview
        today = timezone.localdate()
        for k, s in enumerate(stays[:5]):
            for g, guest in enumerate(guests[: 2 + k % 2] if k else guests):
                ci = today - timedelta(days=(25 + g * 33) if k == 0 else 40 + k * 9 + g * 4)
                co = ci + timedelta(days=2)
                q = stay.quote(s, ci, co, 2)
                b = Booking.objects.create(listing=s, guest=guest, check_in=ci, check_out=co, guests=2, nights=q["nights"],
                                           nightly_total=q["nightly_total"], discount=q["discount"],
                                           cleaning_fee=q["cleaning_fee"], extra_guest_total=q["extra_guest_total"],
                                           stay_total=q["stay_total"], deposit=q["deposit"], total_paid=q["pay_now"],
                                           commission_pct=Decimal("10"), cancellation_policy="moderate", status="completed",
                                           deposit_status="returned")
                stars, text = REVIEWS[(k + g) % len(REVIEWS)]
                StayReview.objects.create(booking=b, author=guest, about_host=True, overall=stars, cleanliness=stars,
                                          accuracy=5, location=5, communication=5, value=4, text=text, published=True)
        stay.publish_reviews()

    def tenders(self, owners):
        from bidding import services as bid_services
        from bidding.models import Bid, Tender
        devs = list(Profile.objects.filter(kind="developer", user__email__endswith="@demo.local").order_by("user__email"))
        if len(devs) < 2:
            return
        plot = owners[1].properties.filter(kind="plot", for_developer=True).first()
        t = Tender.objects.create(owner=owners[1], property=plot, kind="development",
                                  title="Joint venture for a 12-storey corner building",
                                  scope="8 katha corner plot on the 60 ft avenue. Looking for a developer with at least five "
                                        "completed projects for a 12-storey residential building.",
                                  arrangement="jv", expected_owner_share=Decimal("55"), floors_wanted=12,
                                  closes_at=timezone.now() + timedelta(days=18))
        bid_services.publish(t)
        Bid.objects.create(tender=t, developer=devs[0], arrangement="jv", owner_share_pct=Decimal("52"),
                           signing_money=Decimal("9000000"), flats_to_owner=12, flat_size_sqft=1800, floors_offered=12,
                           handover_months=36, delay_penalty_month=Decimal("150000"), interim_rent=True,
                           specification="RCC frame, two lifts, generator, rooftop garden.")
        plot2 = owners[2].properties.filter(kind="plot", for_developer=True).first()
        t2 = Tender.objects.create(owner=owners[2], property=plot2, kind="development",
                                   title="Construction contract for a 9-storey lake-front building",
                                   scope="Turnkey construction of a 9-storey building with basement parking.",
                                   arrangement="construction", floors_wanted=9, closes_at=timezone.now() + timedelta(days=7))
        bid_services.publish(t2)
        flat = owners[3].properties.filter(kind="flat").first()
        t3 = Tender.objects.create(owner=owners[3], property=flat, kind="interior", title="Kitchen and wardrobes for a 4-bedroom flat",
                                   scope="Modular kitchen, four wardrobes and a TV wall.", rooms="Kitchen, 4 bedrooms, living",
                                   area_sqft=2450, style="Warm wood and white", expected_amount=Decimal("1800000"),
                                   closes_at=timezone.now() + timedelta(days=5))
        bid_services.publish(t3)
        Bid.objects.create(tender=t3, developer=devs[1], arrangement="interior", total_price=Decimal("1720000"),
                           duration_months=2, warranty_months=24)

    def shops(self):
        from services.models import ProviderInfo, ServiceCategory, ServiceOffering
        cat = {c.name: c for c in ServiceCategory.objects.all()}
        for email, mobile, name, shop, licence, offers, years, team, emergency in SHOPS:
            user = self.cmd.member(email, mobile, name, ["service"], "BKASH-BKash", company=(shop, licence))
            p = Profile.objects.get(user=user, kind="service")
            if p.offerings.exists():
                continue
            info, _c = ProviderInfo.objects.get_or_create(profile=p)
            info.emergency, info.years, info.team_size = emergency, years, team
            info.save()
            info.sectors.set(Sector.objects.all())
            for cname, title, a, b, unit in offers:
                ServiceOffering.objects.create(provider=p, category=cat[cname], title=title, price_from=Decimal(a),
                                               price_to=Decimal(b), unit=unit)

    def pending(self, owners):
        """Work waiting for the officers, so every staff desk has something to show."""
        _pending_members(self.cmd)
        from bidding import services as bid_services
        from bidding.models import Tender
        from stays.models import Amenity, StayListing
        sectors = {x.order: x for x in Sector.objects.all()}
        D = Decimal
        waiting = [
            dict(kind="plot", title="6 katha plot with a 60 ft frontage", sector=sectors[5], road="8", plot_no="2",
                 size_katha=D("6"), facing="south", road_width_ft=60, permitted_floors=10, for_sale=True,
                 for_developer=True, asking_price=D("57000000"),
                 description="Wide plot on a 60 ft road; papers submitted for review."),
            dict(kind="flat", title="Newly finished 3-bedroom flat near the school", sector=sectors[5], road="8",
                 plot_no="4", floor_no="3", size_sqft=1780, bedrooms=3, bathrooms=3, balconies=2, facing="east",
                 completion="complete", has_lift=True, has_generator=True, parking_spaces=1, gas="line",
                 furnished="semi", for_sale=True, asking_price=D("16800000"),
                 description="Handed over last month. Five minutes from the sector school."),
        ]
        for i, data in enumerate(waiting):
            prop = Property.objects.create(owner=owners[3], **data)
            listing_services.add_photos(prop, photo_set(prop.kind, 20 + i))
            doc = OwnershipDocument(property=prop, doc_type="allotment", original_name="allotment.pdf")
            doc.file.save("allotment.pdf", ContentFile(b"%PDF-1.4 demo document"), save=True)
            listing_services.submit(prop)
            prop.flags = [f for f in prop.flags if "photo" not in str(f).lower()]
            prop.save()
            if prop.kind == "plot":
                t = Tender.objects.create(owner=owners[3], property=prop, kind="development",
                                          title="Joint venture for a 10-storey building on the 60 ft road",
                                          scope="Joint venture for a 10-storey residential building.", arrangement="jv",
                                          expected_owner_share=D("50"), floors_wanted=10,
                                          closes_at=timezone.now() + timedelta(days=21))
                bid_services.publish(t)
        flat = owners[2].properties.filter(kind="flat", for_sale=True).exclude(stay_listings__isnull=False).first()
        if flat:
            s = StayListing.objects.create(
                host=owners[2], property=flat, title="Morning-sun 3-bedroom flat for families",
                description="Bright east-facing flat with cross ventilation, ten minutes from the lake walk.",
                max_guests=6, bedrooms=3, beds=4, bathrooms=3, base_price=D("6500"), weekend_price=D("7500"),
                cleaning_fee=D("1200"), security_deposit=D("5000"), min_nights=1, max_nights=30, instant_book=False,
                cancellation_policy="moderate", status="in_review")
            s.amenities.set(Amenity.objects.all())

    def extras(self, owners, guests):
        """Rentals, featured listings and buyer requests (Part 19)."""
        from listings.models import WantedPost
        for p in Property.objects.filter(kind="flat", owner__in=owners, status="published")[:3]:
            p.for_rent, p.rent_amount = True, Decimal(int((p.size_sqft or 1500) * 30 // 500 * 500))
            p.save(update_fields=["for_rent", "rent_amount"])
        top = list(Property.objects.filter(status="published").order_by("-asking_price").values_list("pk", flat=True)[:3])
        Property.objects.filter(pk__in=top).update(is_featured=True)
        if WantedPost.objects.exists():
            return
        sectors = {x.order: x for x in Sector.objects.all()}
        visitor = Profile.objects.filter(user__email="visitor@demo.local", kind="visitor").first()
        rows = [(visitor, "buy", "flat", sectors.get(7), 3, None, Decimal("25000000"), "Ready flat near the lake for my family."),
                (guests[0], "rent", "flat", None, 2, None, Decimal("45000"), "Need a furnished flat for one year."),
                (guests[1], "buy", "plot", sectors.get(12), None, Decimal("5"), Decimal("50000000"), "Want to build our own house."),
                (owners[0], "buy", "building", None, None, None, Decimal("250000000"), "Looking for a building with rental income.")]
        for author, purpose, kind, sector, beds, katha, budget, note in rows:
            if author:
                WantedPost.objects.create(author=author, purpose=purpose, kind=kind, sector=sector, bedrooms=beds,
                                          min_katha=katha, budget=budget, note=note,
                                          expires_on=timezone.localdate() + timedelta(days=45))

    def saved(self):
        from accounts.models import User
        from listings.models import SavedProperty
        user = User.objects.filter(email="visitor@demo.local").first()
        if not user or user.saved_properties.exists():
            return
        for prop in Property.objects.filter(status="published").order_by("-asking_price")[:4]:
            SavedProperty.objects.create(user=user, property=prop)

    def notices(self):
        if Notice.objects.count() > 2:
            return
        Notice.objects.create(title="Lake walk lights upgraded",
                              body="New LED lights now run the full length of the lake walk from 6 pm to 6 am.")
        Notice.objects.create(title="Water supply maintenance on Saturday",
                              body="Sectors 9 to 12 will have low pressure from 10 am to 2 pm.")


PENDING_MEMBERS = [
    ("applicant1@demo.local", "01766666631", "Kamrul Islam", "owner", None),
    ("applicant2@demo.local", "01766666632", "Rezaul Karim", "developer", ("Shapla Builders Ltd.", "TL-DHK-411208")),
    ("applicant3@demo.local", "01766666633", "Farzana Haque", "visitor", None),
]


def _doc_image(title, name, number):
    """A plain scanned-paper picture, so officers have something to open in the demo."""
    from io import BytesIO

    from PIL import Image, ImageDraw
    img = Image.new("RGB", (1000, 640), (246, 244, 238))
    d = ImageDraw.Draw(img)
    d.rectangle([24, 24, 976, 616], outline=(15, 61, 62), width=4)
    d.rectangle([24, 24, 976, 110], fill=(15, 61, 62))
    d.text((50, 55), title.upper(), fill=(255, 255, 255))
    d.rectangle([60, 160, 300, 460], fill=(214, 222, 219))
    d.ellipse([120, 200, 240, 320], fill=(170, 184, 180))
    d.rectangle([100, 330, 260, 440], fill=(170, 184, 180))
    for i, (k, v) in enumerate([("Name", name), ("Number", number), ("Issued", "12 March 2019"), ("Status", "Demo document")]):
        d.text((340, 180 + i * 60), k, fill=(102, 119, 111))
        d.text((480, 180 + i * 60), v, fill=(21, 33, 29))
        d.line([(340, 205 + i * 60), (920, 205 + i * 60)], fill=(220, 228, 224))
    buf = BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue()


def _pending_members(cmd):
    from verification.models import DocumentType, VerificationDocument, VerificationRequest
    for i, (email, mobile, name, kind, company) in enumerate(PENDING_MEMBERS):
        user = cmd.member(email, mobile, name, [kind], "BKASH-BKash", company=company, sector="Sector 5")
        p = Profile.objects.get(user=user, kind=kind)
        if p.verifications.exists():
            continue
        Profile.objects.filter(pk=p.pk).update(is_verified=False, status=Profile.Status.UNDER_REVIEW)
        req = VerificationRequest.objects.create(profile=p, status="submitted",
                                                 submitted_at=timezone.now() - timedelta(hours=5 + i * 9))
        for dt in DocumentType.objects.filter(required=True):
            if kind not in [k.strip() for k in dt.kinds.split(",")]:
                continue
            doc = VerificationDocument(request=req, doc_type=dt, number=f"{1990000000 + i * 7919}", original_name="scan.jpg")
            doc.file.save("scan.jpg", ContentFile(_doc_image(dt.name, name, doc.number)), save=True)
