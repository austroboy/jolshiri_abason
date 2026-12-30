"""Make the demo site about ten times fuller: many owners, plots, buildings, flats, stays with reviews,
tenders with bids, shops and visitors. Run after seed_demo:

    manage.py seed_more              # factor 10 (about 200 more listings)
    manage.py seed_more --factor 2   # a smaller set

Every account uses the demo password and the same registration path as a real member, so payments and the
accounts books stay consistent. Safe to run again: it skips accounts that already have listings.
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Profile
from core.models import Notice, Sector
from listings import services as listing_services
from listings.models import OwnershipDocument, Property, SavedProperty

from ._demo_images import photo_set, picture
from .seed_demo import Command as Demo

FIRST = ["Abdul", "Abu", "Aminul", "Anwar", "Arif", "Asif", "Ayesha", "Faisal", "Farhan", "Fatema", "Habib", "Hasan",
         "Imtiaz", "Jahanara", "Jamal", "Kamal", "Khaled", "Labiba", "Mahfuz", "Maksud", "Masud", "Mehedi", "Mitu",
         "Mizanur", "Monir", "Nadia", "Nasrin", "Nazmul", "Nusrat", "Rafiq", "Rakib", "Rashed", "Rezwana", "Rokeya",
         "Sabbir", "Sadia", "Saiful", "Salma", "Sanjida", "Shafiq", "Shahana", "Shakil", "Sharmin", "Shirin", "Sohel",
         "Sultana", "Tanvir", "Tasnim", "Touhid", "Zahid", "Zakir", "Zinia"]
LAST = ["Ahmed", "Akter", "Alam", "Ali", "Bhuiyan", "Chowdhury", "Haque", "Hossain", "Islam", "Kabir", "Karim", "Khan",
        "Mahmud", "Mia", "Molla", "Rahman", "Sarkar", "Siddique", "Talukder", "Uddin"]
DEV_COMPANIES = ["Lakeshore Developers Ltd.", "Green Delta Builders", "Purbachal Properties Ltd.", "Concord Homes",
                 "Meghna Construction", "Shanta Housing", "Navana Builders Co.", "Bay Developments", "Rupayan Homes",
                 "Amin Mohammad Builders", "Jamuna Builders", "Sena Kalyan Construction", "Assure Developers",
                 "Sheltech Homes", "Edison Real Estate"]
SHOP_NAMES = ["Bright Electric", "Pure Water Plumbing", "Sector Cool AC", "Fresh Home Cleaning", "Shine Paint House",
              "Safe Lock and Door", "Power Point Generator", "Clear Tank Services", "Green Pest Control",
              "Smart CCTV Bangladesh", "Solar Ghor", "Quick Fix Repairs", "Daily Clean Crew", "Royal Furniture Works",
              "City Lift Maintenance", "Wood Craft Carpentry", "Sparkle Glass and Aluminium", "Prime Tiles Fitting",
              "Comfort Sofa Repair", "Home Gas Line Service", "Blue Pipe Solutions", "Spark Electric Works",
              "Neat Garden Care", "Cool Breeze AC Care", "Laundry Express", "Trusty Locksmith", "Fresh Coat Painters",
              "Fix It Today", "Metro Electric and Sanitary", "Lakeview Interiors", "Signal Internet Setup",
              "Bright Lights and Fans", "AquaPure Filter", "Sun Solar Systems", "Iron Grill Works", "SafeHome Security",
              "Mosquito Net House", "Sector Movers", "Kitchen Care", "Door and Window Doctor"]
VIEW = ["the lake", "the central park", "the lake walk", "a quiet green", "the sector mosque", "the school field",
        "the lake bridge", "the shopping centre"]


def name(r):
    return f"{r.choice(FIRST)} {r.choice(LAST)}"


def flat_data(r, sector, n):
    beds = r.choice([2, 3, 3, 3, 4, 4, 5])
    size = {2: 1150, 3: 1650, 4: 2300, 5: 3300}[beds] + r.randrange(-150, 450, 50)
    floor = r.randint(2, 12)
    furn = r.choice(["full", "semi", "semi", "unfurnished"])
    rate = r.randrange(8500, 14500, 250)
    adj = r.choice(["Bright", "Spacious", "Lake-facing", "Corner", "South-facing", "Quiet", "Newly finished", "Elegant",
                    "Family", "Sunny", "Airy", "Modern"])
    title = f"{adj} {beds}-bedroom flat {r.choice(['near', 'facing', 'beside', 'two minutes from'])} {r.choice(VIEW)}"
    return dict(kind="flat", title=title[:120], sector=sector, road=str(r.randint(1, 18)), plot_no=str(r.randint(1, 40)),
                floor_no=str(floor), size_sqft=size, bedrooms=beds, bathrooms=max(2, beds - r.choice([0, 0, 1])),
                balconies=r.choice([1, 2, 2, 3]), facing=r.choice(["south", "east", "north", "south_east", "north_east", "west"]),
                completion=r.choice(["complete"] * 5 + ["semi"]), has_lift=True, has_generator=r.random() < 0.9,
                parking_spaces=r.choice([0, 1, 1, 1, 2]), gas=r.choice(["line", "line", "cylinder"]),
                service_charge=r.choice([3000, 4000, 5000, 6000, 8000]), furnished=furn, for_sale=True,
                negotiable=r.random() < 0.5, asking_price=Decimal(size * rate // 10000 * 10000),
                description=(f"{beds}-bedroom flat on floor {floor} with {size:,} sq ft, "
                             f"{'fully furnished' if furn == 'full' else 'semi-furnished' if furn == 'semi' else 'ready to furnish'}. "
                             f"Lift, {'generator, ' if r.random() < 0.9 else ''}CCTV and security guard. "
                             f"Walk to {r.choice(VIEW)} in a few minutes. All papers clear for transfer."))


def with_rent(r, d):
    """About a third of flats are offered for rent; some of them only for rent."""
    if d["kind"] == "flat" and r.random() < 0.33:
        d["for_rent"] = True
        d["rent_amount"] = Decimal(int(d["size_sqft"] * r.randrange(22, 42) // 500 * 500))
        if r.random() < 0.55:
            d["for_sale"], d["asking_price"] = False, None
            d["description"] = d["description"].replace("All papers clear for transfer.", "Available for families; two months' advance.")
    return d


def plot_data(r, sector, n):
    katha = Decimal(r.choice([3, 3, 4, 5, 5, 5, 6, 7, 8, 10]))
    rate = r.randrange(6500000, 11500000, 250000)
    corner = r.random() < 0.2
    road = r.choice([25, 30, 30, 40, 40, 60])
    dev = r.random() < 0.35
    title = f"{int(katha)} katha {'corner ' if corner else ''}plot {r.choice(['on a', 'facing a', 'beside a'])} {road} ft road"
    return dict(kind="plot", title=title, sector=sector, road=str(r.randint(1, 18)), plot_no=str(r.randint(1, 60)),
                size_katha=katha, facing=r.choice(["south", "east", "north", "west", "south_east", "north_east"]),
                is_corner=corner, road_width_ft=road, permitted_floors=r.choice([6, 7, 9, 10, 12, 14]),
                soil_test=r.random() < 0.4, for_sale=not dev or r.random() < 0.4, for_developer=dev,
                negotiable=r.random() < 0.6, asking_price=None if dev and r.random() < 0.5 else Decimal(int(katha * rate)),
                description=(f"Level {int(katha)} katha residential plot in {sector}, {road} ft road in front"
                             f"{', corner plot with two open sides' if corner else ''}. "
                             f"{'Open to a joint venture with a reputed developer. ' if dev else ''}"
                             f"Allotment and mutation papers ready."))


def building_data(r, sector, n):
    floors = r.choice([6, 7, 8, 9, 10, 12])
    units = r.choice([2, 2, 3, 4])
    katha = Decimal(r.choice([4, 5, 5, 6, 8]))
    size = floors * units * r.randrange(1200, 1900, 100)
    occ = r.choice(["tenant", "tenant", "vacant", "owner"])
    return dict(kind="building", title=f"{floors}-storey building with {floors * units} flats"
                f"{', fully rented' if occ == 'tenant' else ', ready to move in' if occ == 'vacant' else ''}",
                sector=sector, road=str(r.randint(1, 18)), plot_no=str(r.randint(1, 60)), size_katha=katha, floors=floors,
                units_per_floor=units, size_sqft=size, completion="complete", year_built=r.randint(2018, 2026),
                has_lift=True, has_generator=True, parking_spaces=floors * units // 2, approved_plan=True, occupancy=occ,
                for_sale=True, negotiable=True, asking_price=Decimal(size * r.randrange(7500, 11000, 500) // 100000 * 100000),
                description=(f"{floors}-storey building on {int(katha)} katha with {floors * units} flats, "
                             f"{'steady rental income, ' if occ == 'tenant' else ''}two lifts, generator, substation, "
                             f"rooftop garden and car parking. Approved plan and occupancy certificate available."))


STAY_TITLES = ["Lake-view {b}-bedroom stay", "Quiet {b}-bedroom flat for families", "Bright {b}-bedroom stay near the park",
               "Furnished {b}-bedroom flat with balcony", "Weekend {b}-bedroom getaway by the lake",
               "Spacious {b}-bedroom stay for groups", "Cosy {b}-bedroom flat near the lake walk"]
REVIEW_TEXT = [
    (5, "Clean, quiet and exactly as shown. The balcony view at sunset was the highlight."),
    (5, "Very smooth check-in at the gate and a helpful host. Highly recommended for families."),
    (4, "Comfortable beds and a good kitchen. Parking was a little tight but everything else was great."),
    (5, "We stayed for a wedding in the family. Secure building and the lake walk is close by."),
    (4, "Good value for money. Wi-Fi was fast and the host answered quickly."),
    (5, "Spotless flat, fresh towels and a full kitchen. Will book again."),
    (3, "Nice flat but the lift was under maintenance one day. Host handled it well."),
    (5, "Perfect for a weekend away from the city noise."),
]


class Command(BaseCommand):
    help = "Add many more demo owners, listings, stays, tenders and shops (run after seed_demo)."

    def add_arguments(self, parser):
        parser.add_argument("--factor", type=int, default=10)

    def handle(self, *args, factor=10, **opts):
        self.r = random.Random(4242)
        self.demo = Demo()
        self.demo.stdout = self.stdout
        self.factor = max(1, factor)
        from accounts.models import User
        self.admin = User.objects.filter(is_superuser=True).order_by("pk").first()
        Sector.objects.update(stays_enabled=True)
        self.sectors = list(Sector.objects.filter(is_active=True).order_by("order"))
        n_owner = 4 * self.factor
        owners = self.owners(n_owner)
        guests = self.visitors(3 * self.factor)
        devs = self.developers(max(2, int(1.5 * self.factor)))
        flats = self.listings(owners)
        stays = self.stays(flats)
        self.reviews(stays, guests)
        self.tenders(owners, devs)
        self.shops(4 * self.factor, owners)
        from places import demo as places_demo
        places_demo.install()
        self.saved(guests)
        self.notices()
        self.featured()
        self.wanted(guests + owners, 4 * self.factor)
        from stays import services as stay_services
        stay_services.publish_reviews()
        self.stdout.write(self.style.SUCCESS(
            f"More demo data: {Property.objects.count()} properties, {len(stays)} new stays, "
            f"{Profile.objects.count()} accounts in total."))

    # ---------------------------------------------------------------- people
    def _member(self, email, mobile, nm, kind, company=None, sector=None):
        user = self.demo.member(email, mobile, nm, [kind], self.r.choice(["BKASH-BKash", "NAGAD-Nagad", "VISA-Dutch Bangla",
                                                                          "MASTER-City Bank", "ROCKET-Rocket"]),
                                company=company, sector=sector or self.r.choice(self.sectors).name)
        return Profile.objects.get(user=user, kind=kind)

    def owners(self, n):
        return [self._member(f"owner{100 + i}@demo.local", f"0171{2000000 + i:07d}", name(self.r), "owner") for i in range(n)]

    def visitors(self, n):
        return [self._member(f"visitor{100 + i}@demo.local", f"0181{2000000 + i:07d}", name(self.r), "visitor") for i in range(n)]

    def developers(self, n):
        out = []
        for i in range(min(n, len(DEV_COMPANIES))):
            p = self._member(f"developer{100 + i}@demo.local", f"0191{2000000 + i:07d}", name(self.r), "developer",
                             company=(DEV_COMPANIES[i], f"TL-DHK-{520000 + i * 37}"))
            out.append(p)
        return out

    # ---------------------------------------------------------------- listings
    @transaction.atomic
    def listings(self, owners):
        flats = []
        k = 0
        for oi, owner in enumerate(owners):
            if owner.properties.exists():
                flats += list(owner.properties.filter(kind="flat"))
                continue
            for j in range(self.r.choice([4, 5, 5, 6])):
                sector = self.r.choice(self.sectors)
                kind = self.r.choice(["flat", "flat", "flat", "plot", "plot", "building"])
                data = with_rent(self.r, {"flat": flat_data, "plot": plot_data, "building": building_data}[kind](self.r, sector, k))
                prop = Property.objects.create(owner=owner, **data)
                listing_services.add_photos(prop, photo_set(kind, k + 40))
                doc = OwnershipDocument(property=prop, doc_type="allotment", original_name="allotment.pdf")
                doc.file.save("allotment.pdf", ContentFile(b"%PDF-1.4 demo document"), save=True)
                listing_services.detect_flags(prop)
                prop.flags = [f for f in prop.flags if "photo" not in str(f).lower()]
                prop.save()
                if self.r.random() < 0.06:
                    listing_services.submit(prop)  # a few wait for the officer
                else:
                    listing_services.publish(prop, self.admin, "Demo data")
                    Property.objects.filter(pk=prop.pk).update(
                        published_at=timezone.now() - timedelta(hours=self.r.randint(1, 24 * 45)))
                    if kind == "flat":
                        flats.append(prop)
                k += 1
        return flats

    # ---------------------------------------------------------------- stays
    @transaction.atomic
    def stays(self, flats):
        from stays.models import Amenity, PayoutAccount, StayListing, StayPhoto
        amenities = list(Amenity.objects.all())
        out = []
        for i, prop in enumerate(flats):
            if i % 2 or prop.stay_listings.exists():
                continue
            host = prop.owner
            PayoutAccount.objects.get_or_create(profile=host, defaults={
                "method": self.r.choice(["bank", "bkash", "nagad"]), "account_name": host.user.full_name,
                "account_number": f"0171{self.r.randint(1000000, 9999999)}", "bank_name": "Dutch-Bangla Bank",
                "branch": "Purbachal", "name_checked": True, "changed_at": timezone.now() - timedelta(days=30)})
            b = prop.bedrooms or 2
            price = 2500 + b * 1100 + self.r.randrange(0, 2500, 250)
            s = StayListing.objects.create(
                host=host, property=prop, title=self.r.choice(STAY_TITLES).format(b=b),
                description=prop.description + " Fresh linen, towels, Wi-Fi, a full kitchen and smart TV. "
                                               "Guests are registered at the gate on arrival.",
                max_guests=b * 2, bedrooms=b, beds=b + self.r.choice([0, 1]), bathrooms=prop.bathrooms or b,
                base_price=Decimal(price), weekend_price=Decimal(price + 800), weekly_discount=Decimal("10"),
                monthly_discount=Decimal("20"), cleaning_fee=Decimal(self.r.choice([800, 1000, 1200])),
                security_deposit=Decimal(self.r.choice([3000, 5000])), min_nights=1, max_nights=30,
                instant_book=self.r.random() < 0.6, cancellation_policy=self.r.choice(["flexible", "moderate", "strict"]),
                status="in_review" if self.r.random() < 0.05 else "active",
                nearby="Lake walk (5 minutes)\nSector mosque (8 minutes)\nShopping centre (10 minutes)")
            s.amenities.set(self.r.sample(amenities, k=min(len(amenities), self.r.randint(8, len(amenities)))))
            kinds = ["living", "bedroom", "kitchen", "bathroom", "dining", "exterior"]
            rot = i % len(kinds)
            for j, kind in enumerate((kinds[rot:] + kinds[:rot])[:5]):
                ph = StayPhoto(listing=s, order=j)
                ph.image.save("s.jpg", ContentFile(picture(kind, i * 2 + j).read()), save=False)
                ph.save()
            out.append(s)
        return out

    @transaction.atomic
    def reviews(self, stays, guests):
        from stays import services as stay
        from stays.models import Booking, StayReview
        today = timezone.localdate()
        for k, s in enumerate(stays):
            if s.status != "active":
                continue
            for g in range(self.r.randint(0, 6)):
                guest = self.r.choice(guests)
                ci = today - timedelta(days=self.r.randint(8, 170))
                co = ci + timedelta(days=self.r.randint(1, 4))
                if Booking.objects.filter(listing=s, check_in__lt=co, check_out__gt=ci).exists():
                    continue
                q = stay.quote(s, ci, co, 2)
                b = Booking.objects.create(listing=s, guest=guest, check_in=ci, check_out=co, guests=2, nights=q["nights"],
                                           nightly_total=q["nightly_total"], discount=q["discount"],
                                           cleaning_fee=q["cleaning_fee"], extra_guest_total=q["extra_guest_total"],
                                           stay_total=q["stay_total"], deposit=q["deposit"], total_paid=q["pay_now"],
                                           commission_pct=Decimal("10"), cancellation_policy=s.cancellation_policy,
                                           status="completed", deposit_status="returned")
                stars, text = self.r.choice(REVIEW_TEXT)
                StayReview.objects.create(booking=b, author=guest, about_host=True, overall=stars, cleanliness=stars,
                                          accuracy=max(3, stars), location=5, communication=5, value=max(3, stars - 1),
                                          text=text, published=True)

    # ---------------------------------------------------------------- tenders
    @transaction.atomic
    def tenders(self, owners, devs):
        from bidding import services as bid_services
        from bidding.models import Bid, Tender
        if not devs:
            return
        n = 0
        for owner in owners:
            for prop in owner.properties.filter(status="published"):
                if prop.tenders.exists():
                    continue
                if prop.kind == "plot" and prop.for_developer:
                    jv = self.r.random() < 0.65
                    t = Tender.objects.create(
                        owner=owner, property=prop, kind="development",
                        title=(f"Joint venture for a {prop.permitted_floors}-storey building" if jv else
                               f"Construction of a {prop.permitted_floors}-storey residential building") + f" in {prop.sector}",
                        scope=f"{prop.size_label or ''} plot on a {prop.road_width_ft} ft road. Looking for an experienced "
                              f"developer for a {prop.permitted_floors}-storey residential building with lift and parking.",
                        arrangement="jv" if jv else "construction",
                        expected_owner_share=Decimal(self.r.choice([45, 50, 55])) if jv else None,
                        floors_wanted=prop.permitted_floors, closes_at=timezone.now() + timedelta(days=self.r.randint(3, 30)))
                elif prop.kind == "flat" and self.r.random() < 0.12:
                    t = Tender.objects.create(
                        owner=owner, property=prop, kind="interior",
                        title=self.r.choice(["Full interior for a", "Kitchen and wardrobes for a", "Modern interior for a"])
                        + f" {prop.bedrooms}-bedroom flat",
                        scope="Modular kitchen, wardrobes, false ceiling with lights and a TV wall.",
                        rooms=f"Kitchen, {prop.bedrooms} bedrooms, living and dining", area_sqft=prop.size_sqft,
                        style=self.r.choice(["Warm wood and white", "Modern grey", "Classic", "Minimal"]),
                        expected_amount=Decimal(prop.size_sqft * self.r.choice([600, 800, 1000])),
                        closes_at=timezone.now() + timedelta(days=self.r.randint(3, 20)))
                else:
                    continue
                bid_services.publish(t)
                n += 1
                for dev in self.r.sample(devs, k=min(len(devs), self.r.randint(0, 4))):
                    if t.kind == "interior":
                        Bid.objects.create(tender=t, developer=dev, arrangement="interior",
                                           total_price=Decimal(int(t.expected_amount * Decimal(self.r.uniform(0.85, 1.15)))),
                                           duration_months=self.r.choice([1, 2, 3]), warranty_months=self.r.choice([12, 24, 36]))
                    elif t.arrangement == "jv":
                        Bid.objects.create(tender=t, developer=dev, arrangement="jv",
                                           owner_share_pct=Decimal(self.r.choice([45, 48, 50, 52, 55])),
                                           signing_money=Decimal(self.r.randrange(3000000, 15000000, 500000)),
                                           flats_to_owner=self.r.randint(6, 16), flat_size_sqft=self.r.randrange(1400, 2200, 100),
                                           floors_offered=t.floors_wanted, handover_months=self.r.choice([30, 36, 42, 48]),
                                           delay_penalty_month=Decimal(self.r.choice([100000, 150000, 200000])),
                                           interim_rent=self.r.random() < 0.6,
                                           specification="RCC frame, two lifts, generator, substation, rooftop garden.")
                    else:
                        Bid.objects.create(tender=t, developer=dev, arrangement="construction",
                                           total_price=Decimal(self.r.randrange(60000000, 160000000, 1000000)),
                                           duration_months=self.r.choice([18, 24, 30]), warranty_months=12)
        return n

    # ---------------------------------------------------------------- shops
    @transaction.atomic
    def shops(self, n, owners=()):
        from services import catalog
        from services.models import ProviderInfo, ServiceCategory, ServiceOffering, StaffNeed, StaffOffer

        from . import _demo_services as D
        catalog.install()
        cats = {c.name: c for c in ServiceCategory.objects.all()}

        def offer(p, names):
            want = [cats[x] for x in names if x in cats]
            have = set(p.offerings.values_list("category_id", flat=True))
            if have == {c.pk for c in want}:
                return
            p.offerings.all().delete()  # older demo data had random services; make them match the name
            for c in want:
                lo, hi, unit = D.OVERRIDE.get(c.name) or D.PRICES.get(c.group) or (
                    self.r.choice([500, 800, 1000, 1500, 2500]), None, self.r.choice(["job", "item", "visit"]))
                hi = hi or lo * self.r.choice([2, 3, 4])
                ServiceOffering.objects.create(provider=p, category=c, title=c.name, price_from=Decimal(lo),
                                               price_to=Decimal(hi), unit=unit)

        def info_for(p, ptype, gender="", qual="", years=None):
            info, _c = ProviderInfo.objects.get_or_create(profile=p)
            if _c or not info.rating:
                info.emergency = ptype == "shop" and self.r.random() < 0.4
                info.years = years or self.r.randint(2, 20)
                info.team_size = None if ptype == "individual" else self.r.randint(2, 40)
                info.jobs_done = self.r.randint(5, 320)
                info.review_count = self.r.randint(3, max(4, info.jobs_done // 3))
                info.rating = Decimal(str(round(self.r.uniform(4.0, 5.0), 2)))
                info.avg_response_minutes = self.r.choice([15, 20, 30, 45, 60, 90])
                info.sectors.set(self.r.sample(self.sectors, k=self.r.randint(4, len(self.sectors))))
            info.provider_type, info.gender, info.qualification = ptype, gender, qual
            if ptype == "individual":
                info.hours = self.r.choice(["Evenings, 4 pm to 9 pm", "Saturday to Thursday, after 3 pm",
                                            "Mornings and evenings", "Any time, by appointment"])
            info.save()
            return info

        def no_emergency_unless_repairs(p):
            fix = {"electrical", "sanitary", "appliance", "building", "home", "health", "tech"}
            if not p.offerings.filter(category__group__in=fix).exists():
                ProviderInfo.objects.filter(profile=p).update(emergency=False)

        names = list(D.SHOPS)
        for i, shop in enumerate(names[: max(n, 40) + 21]):
            p = self._member(f"service{100 + i}@demo.local", f"0161{2000000 + i:07d}", name(self.r), "service",
                             company=(shop, f"TL-RUP-{700000 + i * 41}"))
            info_for(p, "shop")
            offer(p, D.SHOPS[shop])
            no_emergency_unless_repairs(p)
        for i, (agency, cat_names, posts) in enumerate(D.AGENCIES):
            p = self._member(f"service{300 + i}@demo.local", f"0162{2000000 + i:07d}", name(self.r), "service",
                             company=(agency, f"TL-RUP-{810000 + i * 53}"))
            info_for(p, "company")
            offer(p, cat_names)
            if not p.staff_offers.exists():
                for cname, title, avail, shift, yrs, quals, pay in posts:
                    o = StaffOffer.objects.create(provider=p, category=cats[cname], title=title, available=avail,
                                                  shift=shift, min_experience=yrs, qualifications=quals,
                                                  monthly_rate=Decimal(pay))
                    o.sectors.set(self.r.sample(self.sectors, k=self.r.randint(0, 6)))
        for i, (person, gender, cat_names, qual, yrs) in enumerate(D.PEOPLE):
            p = self._member(f"service{400 + i}@demo.local", f"0163{2000000 + i:07d}", person, "service",
                             company=("", ""))
            if p.display_name != person:
                Profile.objects.filter(pk=p.pk).update(display_name=person, company_name="")
            info_for(p, "individual", gender, qual, yrs)
            offer(p, cat_names)
        owners = list(owners) or list(Profile.objects.filter(kind="owner", status="active")[:20])
        if owners and not StaffNeed.objects.exists():
            for cname, count, shift, req, pay in D.NEEDS:
                StaffNeed.objects.create(author=self.r.choice(owners), category=cats[cname], count=count, shift=shift,
                                         sector=self.r.choice(self.sectors), requirements=req, budget=Decimal(pay),
                                         start_on=timezone.localdate() + timedelta(days=self.r.randint(3, 20)),
                                         expires_on=timezone.localdate() + timedelta(days=self.r.randint(15, 45)))

    def saved(self, guests):
        props = list(Property.objects.filter(status="published"))
        for g in guests[: max(1, len(guests) // 2)]:
            for p in self.r.sample(props, k=min(len(props), self.r.randint(1, 6))):
                SavedProperty.objects.get_or_create(user=g.user, property=p)

    def featured(self):
        flats = Property.objects.filter(kind="flat", status="published")
        if not flats.filter(for_rent=True).exists() or flats.filter(for_rent=True).count() < flats.count() // 5:
            # data seeded before rentals existed: offer about a third of the flats for rent too
            for p in flats.filter(for_rent=False):
                if self.r.random() < 0.33:
                    p.for_rent = True
                    p.rent_amount = Decimal(int((p.size_sqft or 1400) * self.r.randrange(22, 42) // 500 * 500))
                    p.save(update_fields=["for_rent", "rent_amount"])
        if Property.objects.filter(is_featured=True).count() >= 12:
            return
        pks = list(Property.objects.filter(status="published").values_list("pk", flat=True))
        Property.objects.filter(pk__in=self.r.sample(pks, k=min(len(pks), 12))).update(is_featured=True)

    @transaction.atomic
    def wanted(self, people, n):
        from listings.models import WantedPost
        if WantedPost.objects.count() >= n:
            return
        notes = ["Looking for a ready flat for my family, close to a school.",
                 "Prefer a south or east facing unit with a lift and generator.",
                 "Cash buyer; can close quickly if the papers are clear.",
                 "Returning from abroad; need a furnished flat for at least one year.",
                 "Want a plot on a 30 ft or wider road to build our own house.",
                 "Looking for a building with rental income as an investment.",
                 "Need parking for two cars.", ""]
        for i in range(n):
            who = self.r.choice(people)
            purpose = "rent" if self.r.random() < 0.3 else "buy"
            kind = "flat" if purpose == "rent" else self.r.choice(["flat", "flat", "plot", "plot", "building"])
            sector = self.r.choice(self.sectors) if self.r.random() < 0.7 else None
            budget = (Decimal(self.r.randrange(30000, 90000, 5000)) if purpose == "rent" else
                      Decimal(self.r.randrange(15000000, 60000000, 2500000)) if kind != "building" else
                      Decimal(self.r.randrange(150000000, 400000000, 10000000)))
            w = WantedPost.objects.create(
                author=who, purpose=purpose, kind=kind, sector=sector, budget=budget,
                bedrooms=self.r.choice([2, 3, 3, 4]) if kind == "flat" else None,
                min_katha=Decimal(self.r.choice([3, 4, 5, 6])) if kind == "plot" else None,
                note=self.r.choice(notes), expires_on=timezone.localdate() + timedelta(days=self.r.randint(10, 60)))
            WantedPost.objects.filter(pk=w.pk).update(created_at=timezone.now() - timedelta(hours=self.r.randint(1, 24 * 40)))

    def notices(self):
        extra = [("Annual general meeting of plot owners", "The owners' meeting is on 15 January at the community hall, 10 am."),
                 ("New bus route to the city", "A shuttle now runs from the main gate to the city every 30 minutes, 7 am to 10 pm."),
                 ("Mosquito control drive", "Spraying in all sectors this week, 5 pm to 7 pm. Please keep windows closed."),
                 ("Lake walk closed for repair", "The north section of the lake walk is closed for two days for tile repair.")]
        for title, body in extra:
            Notice.objects.get_or_create(title=title, defaults={"body": body})
        from core import notice_bn
        notice_bn.install()
