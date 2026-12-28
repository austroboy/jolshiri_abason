"""Create the administrator, plans, demo users and sample notices. Safe to run again."""
from decimal import Decimal
from types import SimpleNamespace

from django.core.management.base import BaseCommand
from django.db import transaction

from django.contrib.auth.models import Group, Permission
from django.core.files.base import ContentFile
from django.utils import timezone

from accounts.models import Profile, User
from core.models import Notice, Plot, Sector, SiteSetting
from listings import services as listing_services
from listings.models import OwnershipDocument, Property
from verification.models import DocumentType, VerificationRequest

from ._demo_images import photo_set, picture
from payments import services
from payments.models import Coupon, GatewaySetting, Payment, Plan
from payments.sslcommerz import SSLCommerz

ADMIN = ("admin@jolshiri.local", "01700000000", "Platform Admin", "Admin@12345")
DEMO_PASSWORD = "Demo@12345"
DEMO = [
    ("owner@demo.local", "01711111111", "Rahim Uddin", ["owner", "visitor"], "VISA-Dutch Bangla"),
    ("visitor@demo.local", "01722222222", "Nusrat Jahan", ["visitor"], "BKASH-BKash"),
    ("developer@demo.local", "01733333333", "Karim Hasan", ["developer"], "IBBL-Islami Bank"),
    ("service@demo.local", "01744444444", "Sumon Mia", ["service"], "NAGAD-Nagad"),
    ("developer2@demo.local", "01755555555", "Farhana Akter", ["developer"], "MASTER-City Bank"),
]
COMPANY2 = ("Skyline Homes Ltd.", "TL-DHK-309877")
COMPANY = {"developer": ("Lakeview Builders Ltd.", "TL-DHK-204511"),
           "service": ("Sumon Electric and Sanitary", "TL-RUP-88213")}
# Example prices only. The Authority sets the real ones in the admin.
PLANS = [
    ("owner", "Owner, 1 year", "Post and manage property for a full year", 3000, 2500, 365, True, True),
    ("visitor", "Visitor, 1 year", "Full access for a year", 300, 300, 365, False, True),
    ("visitor", "Guest pass, 30 days", "Short plan for a stay or a quick search", 100, 100, 30, False, False),
    ("developer", "Developer company, 1 year", "Bid on plot and interior tenders", 10000, 8000, 365, True, True),
    ("service", "Service shop, 1 year", "Receive service requests from residents", 2000, 1500, 365, True, True),
]


class Command(BaseCommand):
    help = "Create demo data for local testing."

    def add_arguments(self, parser):
        parser.add_argument("--history-months", type=int, default=0,
                            help="Months of demo finance history (default: since July 2025).")

    @transaction.atomic
    def handle(self, *args, **opts):
        from django.conf import settings
        settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"  # no demo emails in the console
        site = SiteSetting.load()
        site.support_phone = site.support_phone or "+880 1700-000000"
        site.support_email = site.support_email or "support@jolshiri.local"
        site.save()
        GatewaySetting.load()
        from accounting import demo as books
        books.setup()

        email, mobile, name, pw = ADMIN
        admin = User.objects.filter(email=email).first()
        if not admin:
            admin = User.objects.create_superuser(email=email, mobile=mobile, password=pw, full_name=name)
            self.stdout.write(self.style.SUCCESS(f"Admin created: {email} / {pw}"))

        if not Plan.objects.exists():
            for i, (kind, pname, desc, reg, ren, days, review, default) in enumerate(PLANS):
                plan = Plan(kind=kind, name=pname, description=desc, registration_fee=Decimal(reg),
                            renewal_fee=Decimal(ren), validity_days=days, requires_review=review,
                            is_default=default, sort_order=i)
                plan._changed_by = admin
                plan.save()
            Coupon.objects.get_or_create(code="LAUNCH50", defaults={
                "discount_type": "percent", "value": Decimal(50), "applies_to": "registration",
                "reason": "Launch offer for the first members", "approved_by": admin, "max_uses": 200})
            Coupon.objects.get_or_create(code="AUTHORITY100", defaults={
                "discount_type": "percent", "value": Decimal(100), "kinds": "visitor",
                "reason": "Waiver for the Authority's own staff", "approved_by": admin, "max_uses": 50})

        for email, mobile, name, kinds, method in DEMO:
            company = COMPANY2 if email.startswith("developer2") else None
            self.member(email, mobile, name, kinds, method, company=company)

        self.master_data()
        self.staff()
        for profile in Profile.objects.filter(user__email__endswith="@demo.local"):
            if not profile.verifications.exists():
                VerificationRequest.objects.create(profile=profile, status="approved", submitted_at=timezone.now(),
                                                   decided_at=timezone.now(), decided_by=admin)
        self.listings(admin)
        self.tenders()
        self.stays(admin)
        self.services_demo()
        self.chats()
        self.finance_staff()
        from operations import demo as ops_demo
        ops_demo.run(admin, self.stdout)
        if books.history(admin, months=opts.get("history_months") or None):
            self.stdout.write("Demo books written: about 18 months of fees, costs, bank deductions and closed periods.")

        if not Notice.objects.exists():
            Notice.objects.create(title="Welcome to the Jolshiri Abashon platform",
                                  body="Verified owners can now post plots, buildings and flats.", pinned=True)
            Notice.objects.create(title="Gate 2 closed on Friday for road work",
                                  body="Please use Gate 1 between 8 am and 6 pm.")
        from .showcase import Showcase
        Showcase(self, admin).run()
        from stays import services as stay_services
        stay_services.publish_reviews()
        self.stdout.write(self.style.SUCCESS(f"Demo users ready. Password for all: {DEMO_PASSWORD}"))

    def member(self, email, mobile, name, kinds, method, company=None, sector="Sector 7"):
        """A paid, verified member, registered through the same payment path as a real one (demo mode)."""
        mock = SSLCommerz(SimpleNamespace(mode="mock", store_id="", store_password=""))
        user = User.objects.filter(email=email).first()
        if not user:
            user = User.objects.create_user(email=email, mobile=mobile, password=DEMO_PASSWORD, full_name=name,
                                            email_verified=True, mobile_verified=True)
        for kind in kinds:
            comp, licence = company or COMPANY.get(kind, ("", ""))
            profile, _c = Profile.objects.get_or_create(user=user, kind=kind, defaults={
                "display_name": name, "status": Profile.Status.PAYMENT_PENDING, "sector": sector,
                "company_name": comp, "trade_licence_no": licence})
            if profile.memberships.exists():
                continue
            plan = services.default_plan(kind)
            pay = services.create_payment(profile=profile, purpose=Payment.Purpose.REGISTRATION,
                                          amount=plan.registration_fee, plan=plan,
                                          description=f"Registration: {profile.get_kind_display()} account, {plan.name}")
            vid = services.mock_val_id()
            pay.gateway_data = {"mock_val_id": vid, "mock_method": method}
            pay.status = Payment.Status.PENDING
            pay.save()
            services.apply_validation(pay.pk, mock._mock_validate(vid))
            profile.refresh_from_db()
            profile.is_verified = True
            profile.status = Profile.Status.ACTIVE
            profile.save()
        return user

    def master_data(self):
        if not Sector.objects.exists():
            for i in range(1, 19):
                civ = i in (1, 2)
                Sector.objects.create(name=f"Sector {i}", order=i, civilian_purchase_allowed=civ, stays_enabled=i in (4, 7),
                                      sale_rule=("Civilian purchase permitted in this sector." if civ else
                                                 "Purchase limited to eligible members under the Authority's rules."))
        if not Plot.objects.exists():
            for sec in Sector.objects.filter(order__in=[1, 4, 7, 12]):
                for road in ("3", "5", "11"):
                    for n in range(1, 9):
                        Plot.objects.create(sector=sec, road=road, plot_no=str(n * 2), size_katha=[3, 5, 5, 10][n % 4])
        if not DocumentType.objects.exists():
            rows = [
                ("NID or passport", "owner,visitor,developer,service", True, False, "Both sides, clearly readable"),
                ("Allotment or ownership paper", "owner", True, False, "Allotment letter, deed or mutation"),
                ("Power of attorney", "owner", False, False, "Only if acting for the owner"),
                ("Trade licence", "developer,service", True, True, "Current year"),
                ("TIN certificate", "developer", True, False, ""),
                ("BIN or VAT registration", "developer", False, False, ""),
                ("Certificate of incorporation", "developer", True, False, ""),
                ("REHAB membership or RAJUK enlistment", "developer", False, True, "If you have one"),
                ("Shop photograph", "service", True, False, "Front of the shop with the sign board"),
                ("Technician licence", "service", False, True, "Electrical or gas work, where required"),
            ]
            for i, (n, k, req, exp, h) in enumerate(rows):
                DocumentType.objects.create(name=n, kinds=k, required=req, has_expiry=exp, help_text=h, order=i)

    def staff(self):
        groups = {
            "Verification officer": ["verification.decide_verification", "verification.view_identity_documents",
                                     "listings.review_property", "listings.view_private_location",
                                     "bidding.review_tender", "messaging.review_message_reports",
                                     "stays.review_stay", "stays.view_guest_register"],
            "Finance officer": ["stays.manage_payouts", "stays.approve_payouts", "accounting.view_finance",
                                "accounting.post_journal"],
            "Finance manager": ["accounting.view_finance", "accounting.post_journal", "accounting.close_period",
                                "stays.approve_payouts"],
            "Gate security": ["stays.view_guest_register"],
            "Listing reviewer": ["listings.review_property"],
        }
        for name, perms in groups.items():
            g, _c = Group.objects.get_or_create(name=name)
            for code in perms:
                app, cod = code.split(".")
                g.permissions.add(Permission.objects.get(content_type__app_label=app, codename=cod))
        if not User.objects.filter(email="officer@jolshiri.local").exists():
            u = User.objects.create_user("officer@jolshiri.local", "01799999999", "Officer@12345",
                                         full_name="Verification Officer", is_staff=True,
                                         email_verified=True, mobile_verified=True)
            u.groups.add(Group.objects.get(name="Verification officer"))
            self.stdout.write(self.style.SUCCESS("Officer created: officer@jolshiri.local / Officer@12345"))

    def finance_staff(self):
        if not User.objects.filter(email="finance@jolshiri.local").exists():
            u = User.objects.create_user("finance@jolshiri.local", "01788888888", "Finance@12345",
                                         full_name="Finance Officer", is_staff=True,
                                         email_verified=True, mobile_verified=True)
            u.groups.add(Group.objects.get(name="Finance officer"), Group.objects.get(name="Finance manager"))
            self.stdout.write(self.style.SUCCESS("Finance officer created: finance@jolshiri.local / Finance@12345"))

    def listings(self, admin):
        owner = Profile.objects.filter(user__email="owner@demo.local", kind="owner").first()
        if not owner or owner.properties.exists():
            return
        s = {x.order: x for x in Sector.objects.all()}
        demo = [
            dict(kind="plot", title="South-facing 5 katha plot beside the lake", sector=s[12], road="5", plot_no="6",
                 size_katha=Decimal("5"), dimensions="45 ft × 80 ft", facing="south", road_width_ft=40,
                 permitted_floors=9, for_sale=True, for_developer=True, asking_price=Decimal("42500000"),
                 description="Level plot on a 40 ft road, two minutes from the lake walk. Boundary wall done. "
                             "Open to a sale or a joint venture with a reputed developer."),
            dict(kind="plot", title="Corner 10 katha plot on the main road", sector=s[1], road="3", plot_no="4",
                 size_katha=Decimal("10"), facing="north_east", is_corner=True, road_width_ft=60, permitted_floors=12,
                 for_sale=True, asking_price=Decimal("98000000"), soil_test=True,
                 description="Rare corner plot with two road frontages. Soil test report available."),
            dict(kind="building", title="9-storey building, flats ready for sale", sector=s[7], road="11", plot_no="8",
                 size_katha=Decimal("5"), floors=9, units_per_floor=2, size_sqft=32000, completion="complete",
                 year_built=2025, has_lift=True, has_generator=True, parking_spaces=16, approved_plan=True,
                 occupancy="vacant", for_sale=True, asking_price=Decimal("315000000"),
                 description="Completed building with two units per floor, lift, generator and 16 car parks."),
            dict(kind="flat", title="Furnished 3-bedroom flat with lake view", sector=s[7], road="11", plot_no="8",
                 floor_no="6", size_sqft=2150, bedrooms=3, bathrooms=3, balconies=2, facing="south",
                 completion="complete", has_lift=True, has_generator=True, parking_spaces=1, gas="line",
                 service_charge=6000, furnished="full", for_sale=True, asking_price=Decimal("21500000"),
                 description="Bright south-facing flat on the sixth floor, fully furnished, with one car park."),
            dict(kind="flat", title="Semi-complete 4-bedroom flat, choose your finish", sector=s[4], road="3", plot_no="10",
                 floor_no="3", size_sqft=2600, bedrooms=4, bathrooms=4, balconies=3, facing="east",
                 completion="semi", has_lift=True, parking_spaces=1, gas="cylinder", furnished="unfurnished",
                 for_sale=True, asking_price=Decimal("23400000"),
                 description="Structure, wiring and plumbing complete. Interior to the buyer's choice."),
        ]
        for i, data in enumerate(demo):
            prop = Property.objects.create(owner=owner, **data)
            listing_services.add_photos(prop, photo_set(prop.kind, i))
            doc = OwnershipDocument(property=prop, doc_type="allotment", original_name="allotment.pdf")
            doc.file.save("allotment.pdf", ContentFile(b"%PDF-1.4 demo document"), save=True)
            listing_services.detect_flags(prop)
            prop.flags = [f for f in prop.flags if "photo" not in str(f).lower()]  # demo photos repeat on purpose
            prop.save()
            listing_services.publish(prop, admin, "Demo data")

    def tenders(self):
        from datetime import timedelta
        from bidding import services as bid_services
        from bidding.models import Bid, DeveloperInfo, PortfolioProject, ProgressPost, Tender
        devs = list(Profile.objects.filter(kind="developer", user__email__endswith="@demo.local").order_by("user__email"))
        for i, d in enumerate(devs):
            DeveloperInfo.objects.get_or_create(profile=d, defaults={
                "does_construction": True, "does_interior": True, "established_year": [2009, 2014][i % 2],
                "team_size": [85, 40][i % 2], "completed_projects": [14, 6][i % 2], "memberships": "REHAB",
                "machinery": "Piling rig, batching plant, tower crane"})
            if not d.portfolio.exists():
                for j, (title, floors) in enumerate([("Lakeside Residence", 9), ("Green Court", 7)]):
                    pp = PortfolioProject(developer=d, title=f"{title} {i + 1}", location="Dhaka", year=2022 + j,
                                          floors=floors, area_sqft=28000, description="Residential building, handed over on time.")
                    pp.image.save("p.jpg", ContentFile(picture("exterior", 4 + i * 2 + j).read()), save=False)
                    pp.save()
        owner = Profile.objects.filter(user__email="owner@demo.local", kind="owner").first()
        if not owner or owner.tenders.exists() or len(devs) < 2:
            return
        plot = owner.properties.filter(kind="plot", for_developer=True).first()
        t = Tender.objects.create(owner=owner, property=plot, kind="development", title="Joint venture for a 9-storey building",
                                  scope="Looking for a reputed developer to build a 9-storey residential building on this 5 katha plot. "
                                        "Joint venture preferred; a construction contract will also be considered.",
                                  arrangement="both", expected_owner_share=Decimal("50"), floors_wanted=9,
                                  closes_at=timezone.now() + timedelta(days=10))
        bid_services.publish(t)
        Bid.objects.create(tender=t, developer=devs[0], arrangement="jv", owner_share_pct=Decimal("50"),
                           signing_money=Decimal("4000000"), flats_to_owner=8, flat_size_sqft=1650, floors_offered=9,
                           handover_months=30, delay_penalty_month=Decimal("100000"), interim_rent=True,
                           specification="RCC frame, branded fittings, lift and generator.")
        Bid.objects.create(tender=t, developer=devs[1], arrangement="jv", owner_share_pct=Decimal("45"),
                           signing_money=Decimal("6500000"), flats_to_owner=7, flat_size_sqft=1650, floors_offered=9,
                           handover_months=26, delay_penalty_month=Decimal("50000"))
        flat = owner.properties.filter(kind="flat", completion="semi").first()
        t2 = Tender.objects.create(owner=owner, property=flat, kind="interior", title="Full interior for a 4-bedroom flat",
                                   scope="Modern interior with kitchen cabinets, wardrobes, false ceiling and lighting.",
                                   rooms="Living, dining, 4 bedrooms, kitchen", area_sqft=2600, style="Modern, light wood",
                                   expected_amount=Decimal("3500000"), closes_at=timezone.now() + timedelta(days=2),
                                   status="open", opens_at=timezone.now())
        b = Bid.objects.create(tender=t2, developer=devs[0], arrangement="interior", total_price=Decimal("3250000"),
                               duration_months=3, warranty_months=12,
                               payment_stages="30% on signing\n40% on material delivery\n30% on handover",
                               items=[{"room": "Kitchen", "item": "Cabinets", "material": "Laminated board", "qty": "1", "rate": "650000"},
                                      {"room": "Bedrooms", "item": "Wardrobes", "material": "MDF", "qty": "4", "rate": "180000"}])
        Bid.objects.create(tender=t2, developer=devs[1], arrangement="interior", total_price=Decimal("3600000"),
                           duration_months=2, warranty_months=24)
        Tender.objects.filter(pk=t2.pk).update(closes_at=timezone.now() - timedelta(hours=1))
        t2.refresh_from_db()
        project = bid_services.award(t2, b)
        m = project.milestones.first()
        m.status = "accepted"
        m.completed_at = timezone.now()
        m.save()
        m2 = project.milestones.all()[1]
        m2.status = "submitted"
        m2.save()
        post = ProgressPost(project=project, milestone=m2, author=devs[0], text="Board and fittings delivered to site.")
        post.photo.save("p.jpg", ContentFile(picture("kitchen", 2).read()), save=False)
        post.save()

    def chats(self):
        from datetime import timedelta
        from messaging import services as chat
        from messaging.models import Conversation, Member, Message
        if Conversation.objects.exists():
            return
        owner = Profile.objects.filter(user__email="owner@demo.local", kind="owner").first()
        visitor = Profile.objects.filter(user__email="visitor@demo.local", kind="visitor").first()
        dev = Profile.objects.filter(user__email="developer@demo.local", kind="developer").first()
        flat = owner.properties.filter(kind="flat", completion="complete").first()
        start = timezone.now() - timedelta(hours=3)
        script = [
            (visitor, "Assalamu alaikum. Is the flat with the lake view still available?"),
            (owner, "Wa alaikum assalam. Yes, it is available."),
            (visitor, "Can I visit on Sunday morning?"),
            (owner, "Yes. Please send a visit request from the listing and I will accept it."),
            (visitor, "Done. Thank you."),
        ]
        conv, _n = chat.find_or_start(visitor, owner, "property", flat.pk)
        for i, (who, text) in enumerate(script):
            m = Message(conversation=conv, sender=who, created_at=start + timedelta(minutes=4 * i))
            m.body = text
            m.save()
        Conversation.objects.filter(pk=conv.pk).update(last_message_at=start + timedelta(minutes=16))
        Member.objects.filter(conversation=conv).update(last_read_at=start + timedelta(minutes=12),
                                                        last_delivered_at=start + timedelta(minutes=16))
        tender = owner.tenders.filter(kind="development").first()
        if dev and tender:
            conv2, _n = chat.find_or_start(dev, owner, "tender", tender.pk)
            m = Message(conversation=conv2, sender=dev, created_at=timezone.now() - timedelta(minutes=30))
            m.body = "We have sent our bid. Is a soil test report available for the plot?"
            m.save()
            Conversation.objects.filter(pk=conv2.pk).update(last_message_at=m.created_at)

    def stays(self, admin):
        from datetime import timedelta
        from payments.models import Payment
        from stays import services as stay
        from stays.models import Amenity, Booking, PayoutAccount, SeasonalPrice, StayListing, StayReview, StaySetting
        StaySetting.load()
        if not Amenity.objects.exists():
            for g, names in {"basic": ["Wi-Fi", "Air conditioning", "Hot water", "Iron", "Hair dryer"],
                             "comfort": ["Smart TV", "Workspace", "Lake view", "Balcony"],
                             "kitchen": ["Kitchen", "Refrigerator", "Microwave", "Gas cooker"],
                             "building": ["Lift", "Generator", "Free parking", "24-hour security"],
                             "safety": ["Smoke alarm", "Fire extinguisher", "First aid kit"]}.items():
                for i, n in enumerate(names):
                    Amenity.objects.create(name=n, group=g, order=i)
        owner = Profile.objects.filter(user__email="owner@demo.local", kind="owner").first()
        if not owner or owner.stay_listings.exists():
            return
        PayoutAccount.objects.get_or_create(profile=owner, defaults={
            "method": "bank", "account_name": owner.user.full_name, "account_number": "1501234567890",
            "bank_name": "Dutch-Bangla Bank", "branch": "Purbachal", "name_checked": True,
            "changed_at": timezone.now() - timedelta(days=10)})
        flat = owner.properties.filter(kind="flat", completion="complete").first()
        s = StayListing.objects.create(
            host=owner, property=flat, title="Lake-view 3-bedroom flat with balcony",
            description="A bright, fully furnished flat on the sixth floor with a long balcony over the lake. "
                        "Three bedrooms, a full kitchen and fast Wi-Fi. Quiet, secure and five minutes from the lake walk.",
            max_guests=6, bedrooms=3, beds=4, bathrooms=3, base_price=Decimal("6000"), weekend_price=Decimal("7500"),
            weekly_discount=Decimal("10"), monthly_discount=Decimal("25"), cleaning_fee=Decimal("1500"),
            extra_guest_fee=Decimal("500"), extra_guest_after=4, security_deposit=Decimal("5000"),
            min_nights=1, max_nights=60, instant_book=True, cancellation_policy="moderate", status="active",
            nearby="Lake walk (5 minutes)\nShopping centre (10 minutes)\nHospital (15 minutes)")
        s.amenities.set(Amenity.objects.exclude(name__in=["Workspace", "Microwave"]))
        today = timezone.localdate()
        SeasonalPrice.objects.create(listing=s, name="Winter holidays", start=today + timedelta(days=20),
                                     end=today + timedelta(days=30), price=Decimal("8000"))
        guest = Profile.objects.filter(user__email="visitor@demo.local").first()

        def booked(ci, co, status, method):
            b = stay.hold(s, guest, ci, co, 3) if ci >= today else None
            if b is None:
                q = stay.quote(s, ci, co, 3)
                b = Booking.objects.create(listing=s, guest=guest, check_in=ci, check_out=co, guests=3, nights=q["nights"],
                                           nightly_total=q["nightly_total"], discount=q["discount"],
                                           cleaning_fee=q["cleaning_fee"], extra_guest_total=q["extra_guest_total"],
                                           stay_total=q["stay_total"], deposit=q["deposit"], total_paid=q["pay_now"],
                                           commission_pct=Decimal("10"), cancellation_policy="moderate")
                b.payment = services.create_payment(profile=guest, purpose=Payment.Purpose.BOOKING, amount=q["pay_now"],
                                                    target=b, description=f"Stay {b.code}")
                b.save()
            vid = services.mock_val_id()
            b.payment.gateway_data = {"mock_val_id": vid, "mock_method": method}
            b.payment.status = "pending"
            b.payment.save()
            mock = SSLCommerz(SimpleNamespace(mode="mock", store_id="", store_password=""))
            services.apply_validation(b.payment.pk, mock._mock_validate(vid))
            b.refresh_from_db()
            if status != b.status:
                Booking.objects.filter(pk=b.pk).update(status=status)
            b.refresh_from_db()
            return b

        past = booked(today - timedelta(days=12), today - timedelta(days=9), "completed", "BKASH-BKash")
        Booking.objects.filter(pk=past.pk).update(checked_in_at=timezone.now() - timedelta(days=12),
                                                  released_at=timezone.now() - timedelta(days=11), deposit_status="returned")
        past.guest_list.create(full_name=guest.user.full_name, id_type="nid", id_number="1990123456789")
        StayReview.objects.create(booking=past, author=guest, about_host=True, overall=5, cleanliness=5, accuracy=5,
                                  location=5, communication=5, value=4, published=True,
                                  text="Lovely flat, very clean, and the lake view is beautiful. The host answered quickly.")
        StayReview.objects.create(booking=past, author=owner, about_host=False, overall=5, communication=5, published=True,
                                  text="Kind and tidy guests. Welcome back any time.")
        nxt = booked(today + timedelta(days=5), today + timedelta(days=8), "confirmed", "VISA-Dutch Bangla")
        nxt.guest_list.create(full_name=guest.user.full_name, id_type="nid", id_number="1990123456789")
        stay.publish_reviews()

    def services_demo(self):
        from datetime import timedelta
        from services import logic as svc
        from services.forms import QuoteForm
        from services.models import (ProviderInfo, ServiceCategory, ServiceOffering, ServiceRequest, ServiceReview,
                                     Technician)
        if not ServiceCategory.objects.exists():
            rows = {
                "electrical": [("Wiring and switches", 200), ("Lights and fans", 150), ("Generator and IPS", 300),
                               ("Solar", 300), ("CCTV and intercom", 250)],
                "sanitary": [("Pipe and leak repair", 200), ("Water pump", 250), ("Tank cleaning", 200),
                             ("Bathroom fittings", 150), ("Water filter", 150)],
                "building": [("Masonry and tiles", 250), ("Painting", 250), ("Waterproofing", 300), ("Carpentry", 200),
                             ("Glass and grille", 200)],
                "appliance": [("Air conditioner", 250), ("Refrigerator", 200), ("Washing machine", 200),
                              ("Gas stove", 150), ("Lift service", 400)],
                "home": [("Cleaning", 150), ("Pest control", 200), ("Moving and shifting", 250), ("Gardening", 150),
                         ("Waste removal", 100)],
                "management": [("Caretaker and guard", 300), ("Lift and generator maintenance contract", 400)],
            }
            for g, items in rows.items():
                for i, (n, fee) in enumerate(items):
                    ServiceCategory.objects.create(name=n, group=g, request_fee=Decimal(fee), emergency_fee=Decimal(fee * 3),
                                                   order=i)
        shop = Profile.objects.filter(user__email="service@demo.local", kind="service").first()
        if not shop or shop.offerings.exists():
            return
        info, _c = ProviderInfo.objects.get_or_create(profile=shop)
        info.emergency, info.years, info.team_size = True, 12, 8
        info.save()
        cat = {c.name: c for c in ServiceCategory.objects.all()}
        for cname, title, a, b, unit in [("Wiring and switches", "Full flat rewiring check", 1500, 4000, "job"),
                                         ("Lights and fans", "Ceiling fan fitting", 400, 600, "item"),
                                         ("Generator and IPS", "IPS installation", 2500, 5000, "job"),
                                         ("Pipe and leak repair", "Leak repair", 500, 2500, "job"),
                                         ("Water pump", "Pump repair or replacement", 1200, 8000, "job"),
                                         ("Bathroom fittings", "Basin, commode and shower fitting", 800, 3000, "item")]:
            ServiceOffering.objects.create(provider=shop, category=cat[cname], title=title, price_from=Decimal(a),
                                           price_to=Decimal(b), unit=unit)
        tech = Technician.objects.create(provider=shop, name="Rubel Hossain", phone="01788888888", licence_no="EL-55621",
                                         skills="Wiring, IPS, pumps")
        owner = Profile.objects.filter(user__email="owner@demo.local", kind="owner").first()
        prop = owner.properties.filter(kind="building").first()
        mock = SSLCommerz(SimpleNamespace(mode="mock", store_id="", store_password=""))

        def make(title, catname, desc, days):
            r = ServiceRequest.objects.create(owner=owner, category=cat[catname], property=prop, sector=prop.sector,
                                              address=f"Road {prop.road}, Plot {prop.plot_no}, ground floor", title=title,
                                              description=desc, preferred_date=timezone.localdate() + timedelta(days=days))
            p = svc.submit(r, [shop.pk])
            vid = services.mock_val_id()
            p.gateway_data = {"mock_val_id": vid, "mock_method": "BKASH-BKash"}
            p.status = "pending"
            p.save()
            services.apply_validation(p.pk, mock._mock_validate(vid))
            r.refresh_from_db()
            return r

        done = make("Water pump not starting", "Water pump", "The roof tank pump hums but does not start.", 0)
        f = QuoteForm({"amount": "3500", "visit_charge": "300", "arrival": "Today, 4 pm", "warranty_days": "90",
                       "details": "Replace capacitor and check wiring. Parts included."})
        f.is_valid()
        q = svc.quote(done, shop, f)
        svc.accept(done, q)
        svc.advance(done, shop, "on_the_way", technician=tech)
        svc.advance(done, shop, "in_progress")
        svc.advance(done, shop, "done", code=done.completion_code)
        from services.forms import ReviewForm
        rf = ReviewForm({"overall": 5, "quality": 5, "timeliness": 5, "cost": 4, "conduct": 5,
                         "text": "Came on time, fixed the pump in an hour and cleaned up after."})
        rf.is_valid()
        svc.save_review(done, owner, rf)
        open_req = make("Install IPS for two flats", "Generator and IPS", "Need IPS for lights and fans in two flats.", 3)
        f = QuoteForm({"amount": "28000", "visit_charge": "0", "arrival": "Within 2 days", "warranty_days": "365",
                       "details": "Two 1200 VA units with batteries, wiring and fitting."})
        f.is_valid()
        svc.quote(open_req, shop, f)
