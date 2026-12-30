import os
import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile
from core.models import Plot, Sector, TimeStampedModel
from core.storage import private_storage
from core.validators import doc_extension, doc_size

KATHA_SQFT = Decimal("720")
DECIMAL_SQFT = Decimal("435.6")
SQM_SQFT = Decimal("10.7639")


class PropertyQuerySet(models.QuerySet):
    def visible(self):
        """Published and the owner's registration is still running (SRS MEM-09)."""
        return self.filter(status=Property.Status.PUBLISHED,
                           owner__status__in=[Profile.Status.ACTIVE, Profile.Status.GRACE])


class Property(TimeStampedModel):
    class Kind(models.TextChoices):
        PLOT = "plot", _("Plot")
        BUILDING = "building", _("Building")
        FLAT = "flat", _("Flat")

    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        IN_REVIEW = "in_review", _("In review")
        PUBLISHED = "published", _("Published")
        PAUSED = "paused", _("Paused")
        NEGOTIATION = "negotiation", _("Under negotiation")
        SOLD = "sold", _("Sold")
        EXPIRED = "expired", _("Expired")
        REJECTED = "rejected", _("Rejected")

    class Completion(models.TextChoices):
        NA = "na", _("Not applicable")
        COMPLETE = "complete", _("Complete")
        SEMI = "semi", _("Semi-complete")
        UNDER = "under", _("Under construction")

    FACING = [("", "—"), ("north", _("North")), ("south", _("South")), ("east", _("East")), ("west", _("West")),
              ("north_east", _("North-east")), ("north_west", _("North-west")), ("south_east", _("South-east")),
              ("south_west", _("South-west"))]
    GAS = [("", "—"), ("line", _("Line gas")), ("cylinder", _("Cylinder")), ("none", _("None"))]
    FURNISHED = [("", "—"), ("unfurnished", _("Unfurnished")), ("semi", _("Semi-furnished")), ("full", _("Furnished"))]
    OCCUPANCY = [("", "—"), ("vacant", _("Vacant")), ("owner", _("Owner occupied")), ("tenant", _("Tenanted"))]
    OUTCOME = [("", "—"), ("sold_platform", _("Sold through the platform")), ("sold_elsewhere", _("Sold elsewhere")),
               ("withdrawn", _("Withdrawn"))]

    owner = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="properties",
                              limit_choices_to={"kind": "owner"})
    kind = models.CharField(_("property type"), max_length=10, choices=Kind.choices)
    title = models.CharField(_("title"), max_length=140)
    description = models.TextField(_("description"), blank=True)
    # location: sector is public, the rest is private (SRS LST-06)
    sector = models.ForeignKey(Sector, on_delete=models.PROTECT, verbose_name=_("sector"))
    road = models.CharField(_("road"), max_length=30)
    block = models.CharField(_("block"), max_length=30, blank=True)
    plot_no = models.CharField(_("plot number"), max_length=30)
    master_plot = models.ForeignKey(Plot, null=True, blank=True, on_delete=models.SET_NULL, related_name="claims")
    # land
    size_katha = models.DecimalField(_("land size (katha)"), max_digits=7, decimal_places=2, null=True, blank=True)
    dimensions = models.CharField(_("dimensions"), max_length=60, blank=True, help_text=_("For example 40 ft × 90 ft"))
    facing = models.CharField(_("facing"), max_length=12, choices=FACING, blank=True)
    is_corner = models.BooleanField(_("corner plot"), default=False)
    road_width_ft = models.PositiveSmallIntegerField(_("road width (ft)"), null=True, blank=True)
    permitted_floors = models.PositiveSmallIntegerField(_("permitted floors"), null=True, blank=True)
    soil_test = models.BooleanField(_("soil test done"), default=False)
    # building
    floors = models.PositiveSmallIntegerField(_("number of floors"), null=True, blank=True)
    units_per_floor = models.PositiveSmallIntegerField(_("units per floor"), null=True, blank=True)
    size_sqft = models.PositiveIntegerField(_("floor area (sq ft)"), null=True, blank=True,
                                            help_text=_("Flat size, or total built area of a building"))
    completion = models.CharField(_("completion"), max_length=10, choices=Completion.choices, default=Completion.NA)
    year_built = models.PositiveSmallIntegerField(_("year completed"), null=True, blank=True)
    has_lift = models.BooleanField(_("lift"), default=False)
    has_generator = models.BooleanField(_("generator"), default=False)
    parking_spaces = models.PositiveSmallIntegerField(_("parking spaces"), null=True, blank=True)
    approved_plan = models.BooleanField(_("approved plan"), default=False)
    occupancy = models.CharField(_("occupancy"), max_length=10, choices=OCCUPANCY, blank=True)
    # flat
    floor_no = models.CharField(_("floor"), max_length=10, blank=True)
    bedrooms = models.PositiveSmallIntegerField(_("bedrooms"), null=True, blank=True)
    bathrooms = models.PositiveSmallIntegerField(_("bathrooms"), null=True, blank=True)
    balconies = models.PositiveSmallIntegerField(_("balconies"), null=True, blank=True)
    gas = models.CharField(_("gas"), max_length=10, choices=GAS, blank=True)
    service_charge = models.PositiveIntegerField(_("service charge per month (BDT)"), null=True, blank=True)
    furnished = models.CharField(_("furnishing"), max_length=12, choices=FURNISHED, blank=True)
    # offer
    for_sale = models.BooleanField(_("for sale"), default=True)
    for_developer = models.BooleanField(_("offered to developers (construction or joint venture)"), default=False)
    asking_price = models.DecimalField(_("asking price (BDT)"), max_digits=14, decimal_places=2, null=True, blank=True)
    negotiable = models.BooleanField(_("negotiable"), default=True)
    for_rent = models.BooleanField(_("for rent"), default=False)
    rent_amount = models.DecimalField(_("monthly rent (BDT)"), max_digits=12, decimal_places=2, null=True, blank=True)
    is_featured = models.BooleanField(_("featured"), default=False, db_index=True,
                                      help_text=_("Shown first and marked Featured. Set by staff."))
    available_from = models.DateField(_("available from"), null=True, blank=True)
    video_url = models.URLField(_("video link"), blank=True)
    tour_url = models.URLField(_("360° tour link"), blank=True)
    # workflow
    status = models.CharField(_("status"), max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_confirmed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    review_note = models.CharField(_("review note"), max_length=255, blank=True)
    flags = models.JSONField(default=list, blank=True)
    outcome = models.CharField(_("outcome"), max_length=20, choices=OUTCOME, blank=True)
    views_count = models.PositiveIntegerField(default=0)

    objects = PropertyQuerySet.as_manager()

    MATERIAL_FIELDS = ("kind", "sector_id", "road", "plot_no", "size_katha", "size_sqft", "asking_price", "floors")

    class Meta:
        ordering = ["-published_at", "-created_at"]
        verbose_name = _("property")
        verbose_name_plural = _("properties")
        permissions = [("review_property", "Can review property listings"),
                       ("view_private_location", "Can see plot number and ownership papers")]
        indexes = [models.Index(fields=["status", "kind", "sector"])]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("listings:detail", args=[self.pk])

    CODE_PREFIX = {"plot": "PLT", "building": "BLD", "flat": "FLT"}

    @property
    def code(self):
        """Listing number people can quote on the phone, e.g. JA-FLT-00012."""
        return f"JA-{self.CODE_PREFIX.get(self.kind, 'PRP')}-{self.pk or 0:05d}"

    @property
    def cover(self):
        photos = list(self.photos.all())
        for p in photos:
            if p.is_cover:
                return p
        return photos[0] if photos else None

    @property
    def area_label(self):
        return str(self.sector)

    @property
    def land_sqft(self):
        return int(self.size_katha * KATHA_SQFT) if self.size_katha else None

    @property
    def size_label(self):
        if self.kind == self.Kind.FLAT and self.size_sqft:
            return gettext("%(n)s sq ft") % {"n": f"{self.size_sqft:,}"}
        if self.size_katha:
            k = self.size_katha.normalize()
            return gettext("%(n)s katha") % {"n": f"{k:f}"}
        if self.size_sqft:
            return gettext("%(n)s sq ft") % {"n": f"{self.size_sqft:,}"}
        return ""

    @property
    def price_per_katha(self):
        if self.asking_price and self.size_katha and self.kind == self.Kind.PLOT:
            return (self.asking_price / self.size_katha).quantize(Decimal("1"))
        return None

    @property
    def price_per_sqft(self):
        if self.asking_price and self.size_sqft:
            return (self.asking_price / self.size_sqft).quantize(Decimal("1"))
        return None

    @property
    def chips(self):
        out = []
        if self.size_label:
            out.append(self.size_label)
        if self.kind == self.Kind.PLOT and self.land_sqft:
            out.append(gettext("%(n)s sq ft") % {"n": f"{self.land_sqft:,}"})
        if self.floors:
            out.append(gettext("%(n)s floors") % {"n": self.floors})
        if self.bedrooms:
            out.append(gettext("%(n)s beds") % {"n": self.bedrooms})
        if self.facing:
            out.append(gettext("%(d)s facing") % {"d": self.get_facing_display()})
        if self.is_corner:
            out.append(gettext("Corner"))
        if self.completion not in ("", "na"):
            out.append(self.get_completion_display())
        if self.for_developer:
            out.append(gettext("Developer offer"))
        return out[:5]

    @property
    def status_tone(self):
        return {"published": "ok", "in_review": "info", "draft": "muted", "paused": "warn", "negotiation": "info",
                "sold": "muted", "expired": "bad", "rejected": "bad"}.get(self.status, "muted")

    @property
    def is_live(self):
        return self.status == self.Status.PUBLISHED

    @property
    def needs_confirmation(self):
        if not self.is_live or not self.last_confirmed_at:
            return False
        return (timezone.now() - self.last_confirmed_at).days >= 30


def photo_path(instance, filename):
    return f"listings/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.jpg"


class PropertyPhoto(models.Model):
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to=photo_path)
    ahash = models.CharField(max_length=16, blank=True, db_index=True)
    caption = models.CharField(max_length=120, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_cover = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_cover", "order", "id"]


def ownership_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"ownership/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}"


class OwnershipDocument(TimeStampedModel):
    """Proof of ownership for one property, never public (SRS VER-01)."""

    TYPES = [("allotment", _("Allotment letter")), ("deed", _("Deed or transfer paper")),
             ("mutation", _("Mutation or khatian")), ("tax", _("Holding tax or utility receipt")),
             ("poa", _("Power of attorney")), ("plan", _("Approved building plan")), ("other", _("Other"))]
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(_("document"), max_length=20, choices=TYPES)
    file = models.FileField(_("file"), storage=private_storage, upload_to=ownership_path,
                            validators=[doc_extension, doc_size])
    original_name = models.CharField(max_length=200, blank=True)


class SavedProperty(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_properties")
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="saves")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "property"], name="save_once")]
        ordering = ["-created_at"]


class SavedSearch(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_searches")
    name = models.CharField(max_length=100)
    params = models.JSONField(default=dict)
    alert = models.BooleanField(default=True)
    last_alerted_at = models.DateTimeField(null=True, blank=True)

    def query_string(self):
        from urllib.parse import urlencode
        return urlencode(self.params)


class PropertyChange(models.Model):
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="changes")
    field = models.CharField(max_length=40)
    old_value = models.CharField(max_length=120, blank=True)
    new_value = models.CharField(max_length=120, blank=True)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-at"]


class WantedPost(TimeStampedModel):
    """A buyer or tenant says what they are looking for; owners with a match reply by message."""

    class Purpose(models.TextChoices):
        BUY = "buy", _("To buy")
        RENT = "rent", _("To rent")

    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        FOUND = "found", _("Found")
        CLOSED = "closed", _("Closed")

    author = models.ForeignKey("accounts.Profile", on_delete=models.CASCADE, related_name="wanted_posts")
    purpose = models.CharField(_("I want"), max_length=6, choices=Purpose.choices, default=Purpose.BUY)
    kind = models.CharField(_("property type"), max_length=10, choices=Property.Kind.choices)
    sector = models.ForeignKey("core.Sector", on_delete=models.SET_NULL, null=True, blank=True,
                               verbose_name=_("sector"), help_text=_("Leave empty for any sector."))
    min_katha = models.DecimalField(_("land at least (katha)"), max_digits=6, decimal_places=2, null=True, blank=True)
    min_sqft = models.PositiveIntegerField(_("size at least (sq ft)"), null=True, blank=True)
    bedrooms = models.PositiveSmallIntegerField(_("bedrooms at least"), null=True, blank=True)
    budget = models.DecimalField(_("budget up to (BDT)"), max_digits=14, decimal_places=2, null=True, blank=True,
                                 help_text=_("For rent: per month."))
    note = models.TextField(_("details"), max_length=800, blank=True)
    status = models.CharField(_("status"), max_length=8, choices=Status.choices, default=Status.OPEN, db_index=True)
    expires_on = models.DateField(_("show until"))

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("buyer request")

    def __str__(self):
        return self.title

    @property
    def title(self):
        from django.utils.translation import gettext
        kind = self.get_kind_display()
        if self.bedrooms:
            kind = gettext("%(n)s+ bedroom %(kind)s") % {"n": self.bedrooms, "kind": kind.lower()}
        elif self.min_katha:
            kind = gettext("%(n)s+ katha %(kind)s") % {"n": f"{self.min_katha.normalize():f}", "kind": kind.lower()}
        where = gettext("in %(s)s") % {"s": self.sector} if self.sector else gettext("in any sector")
        kind = kind[:1].upper() + kind[1:]
        # translators: e.g. "3+ bedroom flat" + "in Sector 7"; reorder freely
        return gettext("%(what)s %(where)s") % {"what": kind, "where": where}

    def get_absolute_url(self):
        return reverse("listings:wanted_detail", args=[self.pk])

    @property
    def code(self):
        return f"JA-REQ-{self.pk or 0:05d}"

    def matches(self):
        qs = Property.objects.visible().filter(kind=self.kind)
        qs = qs.filter(for_rent=True) if self.purpose == self.Purpose.RENT else qs.filter(for_sale=True)
        if self.sector_id:
            qs = qs.filter(sector_id=self.sector_id)
        if self.bedrooms:
            qs = qs.filter(bedrooms__gte=self.bedrooms)
        if self.min_katha:
            qs = qs.filter(size_katha__gte=self.min_katha)
        if self.min_sqft:
            qs = qs.filter(size_sqft__gte=self.min_sqft)
        if self.budget:
            qs = qs.filter(rent_amount__lte=self.budget) if self.purpose == self.Purpose.RENT else qs.filter(asking_price__lte=self.budget)
        return qs
