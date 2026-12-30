from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import Profile
from core.models import Plot, Sector
from listings import services
from listings.models import OwnershipDocument, Property

User = get_user_model()


def jpeg(color=(200, 100, 50), exif=False):
    buf = BytesIO()
    img = Image.new("RGB", (400, 300), color)
    kwargs = {}
    if exif:
        ex = Image.Exif()
        ex[0x8825] = {2: (23.0, 48.0, 0.0)}  # GPS info
        kwargs["exif"] = ex
    img.save(buf, "JPEG", **kwargs)
    return SimpleUploadedFile("p.jpg", buf.getvalue(), content_type="image/jpeg")


def member(email, mobile, kind, paid=True):
    u = User.objects.create_user(email, mobile, "Pass@12345", full_name=email.split("@")[0],
                                 email_verified=True, mobile_verified=True)
    p = Profile.objects.create(user=u, kind=kind, display_name=u.full_name,
                               status=Profile.Status.ACTIVE if paid else Profile.Status.PAYMENT_PENDING,
                               valid_until=timezone.now() + timedelta(days=30) if paid else None, is_verified=paid)
    return u, p


@override_settings(MEDIA_ROOT="/tmp/jtest_media", PRIVATE_MEDIA_ROOT="/tmp/jtest_private")
class ListingTests(TestCase):
    def setUp(self):
        self.sector = Sector.objects.create(name="Sector 7", order=7)
        Plot.objects.create(sector=self.sector, road="11", plot_no="8")
        self.ou, self.owner = member("own@x.com", "01811111111", "owner")
        self.vu, self.visitor = member("vis@x.com", "01811111112", "visitor")
        self.pu, self.pending = member("pend@x.com", "01811111113", "visitor", paid=False)

    def login(self, user, profile):
        self.client.force_login(user)
        s = self.client.session
        s["active_profile_id"] = profile.pk
        s.save()

    def make(self, **kw):
        data = dict(owner=self.owner, kind="plot", title="Plot", sector=self.sector, road="11", plot_no="8",
                    size_katha=Decimal("5"), asking_price=Decimal("40000000"))
        data.update(kw)
        return Property.objects.create(**data)

    def test_create_flow_and_submit(self):
        self.login(self.ou, self.owner)
        r = self.client.post(reverse("listings:create_kind", args=["plot"]), {
            "title": "Lake plot", "description": "Nice", "sector": self.sector.pk, "road": "11", "plot_no": "8",
            "size_katha": "5", "for_sale": "on", "asking_price": "40000000", "negotiable": "on", "facing": "south"})
        prop = Property.objects.get(title="Lake plot")
        self.assertRedirects(r, reverse("listings:photos", args=[prop.pk]))
        self.client.post(reverse("listings:photos", args=[prop.pk]), {"action": "upload", "photos": [jpeg(), jpeg((0, 0, 0))]})
        self.assertEqual(prop.photos.count(), 2)
        self.client.post(reverse("listings:upload_document", args=[prop.pk]), {
            "doc_type": "allotment", "file": SimpleUploadedFile("a.pdf", b"%PDF-1.4", content_type="application/pdf")})
        self.client.post(reverse("listings:action", args=[prop.pk]), {"action": "submit"})
        prop.refresh_from_db()
        self.assertEqual(prop.status, Property.Status.IN_REVIEW)
        self.assertEqual(prop.master_plot.plot_no, "8")

    def test_phone_numbers_refused_in_text(self):
        self.login(self.ou, self.owner)
        r = self.client.post(reverse("listings:create_kind", args=["plot"]), {
            "title": "Call 01712-345678", "sector": self.sector.pk, "road": "1", "plot_no": "2",
            "size_katha": "5", "for_sale": "on", "asking_price": "1"})
        self.assertFalse(Property.objects.exists())
        self.assertContains(r, "remove phone numbers")

    def test_photo_metadata_removed(self):
        prop = self.make()
        services.add_photos(prop, [jpeg(exif=True)])
        img = Image.open(prop.photos.first().image.path)
        self.assertFalse(img.getexif().get(0x8825))

    def test_masking_and_paywall(self):
        prop = self.make(status=Property.Status.PUBLISHED, published_at=timezone.now(), description="Secret detail")
        r = self.client.get(prop.get_absolute_url())
        self.assertRedirects(r, f"{reverse('accounts:register')}?next={prop.get_absolute_url()}", fetch_redirect_response=False)
        self.login(self.pu, self.pending)
        r = self.client.get(prop.get_absolute_url())
        self.assertNotContains(r, "Secret detail")
        self.login(self.vu, self.visitor)
        r = self.client.get(prop.get_absolute_url())
        self.assertContains(r, "Secret detail")
        self.assertNotContains(r, "Plot 8")  # plot number stays private

    def test_guest_home_shows_cards(self):
        self.make(status=Property.Status.PUBLISHED, published_at=timezone.now(), title="Visible plot")
        self.make(status=Property.Status.DRAFT, title="Hidden draft")
        r = self.client.get(reverse("core:home"))
        self.assertContains(r, "Visible plot")
        self.assertNotContains(r, "Hidden draft")

    def test_expired_owner_hides_listing(self):
        prop = self.make(status=Property.Status.PUBLISHED, published_at=timezone.now())
        self.assertIn(prop, Property.objects.visible())
        self.owner.status = Profile.Status.EXPIRED
        self.owner.save()
        self.assertNotIn(prop, Property.objects.visible())

    def test_duplicate_claim_flagged(self):
        _u2, other = member("own2@x.com", "01811111119", "owner")
        self.make(status=Property.Status.PUBLISHED)
        p2 = Property.objects.create(owner=other, kind="plot", title="Same", sector=self.sector, road="11", plot_no="8",
                                     size_katha=5, asking_price=1)
        flags = services.detect_flags(p2)
        self.assertTrue(any("claimed by another owner" in f for f in flags))

    def test_material_change_returns_to_review(self):
        prop = self.make(status=Property.Status.PUBLISHED, published_at=timezone.now())
        self.login(self.ou, self.owner)
        self.client.post(reverse("listings:edit", args=[prop.pk]), {
            "title": "Plot", "sector": self.sector.pk, "road": "11", "plot_no": "8", "size_katha": "5",
            "for_sale": "on", "asking_price": "45000000"})
        prop.refresh_from_db()
        self.assertEqual(prop.status, Property.Status.IN_REVIEW)
        self.assertTrue(prop.changes.filter(field="asking_price").exists())

    def test_search_filters(self):
        self.make(status="published", published_at=timezone.now(), title="Small", size_katha=3, asking_price=10)
        self.make(status="published", published_at=timezone.now(), title="Big", size_katha=10, asking_price=99)
        qs, _f = services.filter_properties(Property.objects.visible(), {"min_katha": "5"})
        self.assertEqual([p.title for p in qs], ["Big"])

    def test_ownership_document_is_private(self):
        prop = self.make()
        doc = OwnershipDocument.objects.create(property=prop, doc_type="deed",
                                               file=SimpleUploadedFile("d.pdf", b"%PDF-1.4", content_type="application/pdf"))
        self.login(self.vu, self.visitor)
        self.assertEqual(self.client.get(reverse("listings:document", args=[doc.pk])).status_code, 404)
        self.login(self.ou, self.owner)
        self.assertEqual(self.client.get(reverse("listings:document", args=[doc.pk])).status_code, 200)

    def test_staff_review_publishes(self):
        prop = self.make(status=Property.Status.IN_REVIEW)
        staff = User.objects.create_user("st@x.com", "01811111150", "Pass@12345", full_name="Staff", is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename="review_property"))
        self.client.force_login(staff)
        self.client.post(reverse("listings:review", args=[prop.pk]), {"decision": "approve"})
        prop.refresh_from_db()
        self.assertEqual(prop.status, Property.Status.PUBLISHED)


@override_settings(MEDIA_ROOT="/tmp/jtest_media", PRIVATE_MEDIA_ROOT="/tmp/jtest_private")
class RentWantedToolsTests(TestCase):
    def setUp(self):
        self.sector = Sector.objects.create(name="Sector 7", order=7)
        self.ou, self.owner = member("own2@x.com", "01822222221", "owner")
        self.vu, self.visitor = member("vis2@x.com", "01822222222", "visitor")
        now = timezone.now()
        base = dict(owner=self.owner, sector=self.sector, road="5", plot_no="1", status="published", published_at=now)
        self.sale = Property.objects.create(kind="flat", title="Sale flat", size_sqft=1800, bedrooms=3,
                                            asking_price=Decimal("20000000"), **base)
        self.rent = Property.objects.create(kind="flat", title="Rent flat", size_sqft=1600, bedrooms=3, for_sale=False,
                                            for_rent=True, rent_amount=Decimal("45000"), is_featured=True, **base)

    def login(self, user, profile):
        self.client.force_login(user)
        s = self.client.session
        s["active_profile_id"] = profile.pk
        s.save()

    def test_rent_filter_code_and_featured_first(self):
        r = self.client.get(reverse("listings:search"), {"purpose": "rent"})
        self.assertContains(r, "Rent flat")
        self.assertNotContains(r, "Sale flat")
        self.assertTrue(self.rent.code.startswith("JA-FLT-"))
        r = self.client.get(reverse("listings:search"), {"q": self.sale.code})
        self.assertContains(r, "Sale flat")
        self.assertNotContains(r, "Rent flat")
        qs, _form = services.filter_properties(Property.objects.visible(), {})
        self.assertEqual(list(qs)[0], self.rent)

    def test_rent_needs_amount(self):
        from listings.forms import PropertyForm
        self.assertTrue(hasattr(PropertyForm, "base_fields"))
        self.login(self.ou, self.owner)
        r = self.client.post(reverse("listings:create_kind", args=["flat"]), {
            "title": "New rent", "description": "x", "sector": self.sector.pk, "road": "5", "plot_no": "1",
            "size_sqft": "1500", "bedrooms": "3", "bathrooms": "2", "for_rent": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Property.objects.filter(title="New rent").exists())

    def test_wanted_post_match_and_message(self):
        from listings.models import WantedPost
        self.login(self.vu, self.visitor)
        r = self.client.post(reverse("listings:wanted_new"), {
            "purpose": "rent", "kind": "flat", "sector": self.sector.pk, "bedrooms": "2", "budget": "50000",
            "note": "Family of four"})
        w = WantedPost.objects.get()
        self.assertRedirects(r, w.get_absolute_url())
        self.assertEqual(list(w.matches()), [self.rent])
        self.assertTrue(w.code.startswith("JA-REQ-"))
        r = self.client.post(reverse("listings:wanted_new"), {"purpose": "buy", "kind": "flat", "note": "call 01711111111"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(WantedPost.objects.count(), 1)
        self.client.logout()
        self.assertContains(self.client.get(reverse("listings:wanted_list")), "Family of four")
        self.login(self.ou, self.owner)
        r = self.client.get(w.get_absolute_url())
        self.assertContains(r, "Message the buyer")
        self.assertContains(r, self.rent.code)
        r = self.client.get(reverse("messaging:start", args=[self.visitor.pk]) + f"?about=wanted:{w.pk}")
        self.assertEqual(r.status_code, 302)
        from messaging.models import Conversation
        self.assertEqual(Conversation.objects.get().context_type, "wanted")
        self.login(self.vu, self.visitor)
        self.client.post(reverse("listings:wanted_close", args=[w.pk]), {"found": "1"})
        w.refresh_from_db()
        self.assertEqual(w.status, "found")

    def test_tools_page_and_guides(self):
        r = self.client.get(reverse("core:tools"))
        self.assertContains(r, "data-area")
        self.assertContains(r, "guide-buying-safely")
        self.assertEqual(self.client.get("/p/guide-power-of-attorney/").status_code, 200)
        self.login(self.vu, self.visitor)
        self.assertContains(self.client.get(self.sale.get_absolute_url(), follow=True), "data-emi")
