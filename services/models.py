import builtins
import secrets
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile
from core.models import Sector, TimeStampedModel
from listings.models import Property

from . import catalog

MONEY = {"max_digits": 12, "decimal_places": 2}


class ServiceCategory(models.Model):
    """Set by the admin, with the request fee of each (SRS SRV-03, SRV-04)."""

    GROUPS = [(k, v[0]) for k, v in catalog.GROUPS.items()]
    name = models.CharField(_("name"), max_length=80, unique=True)
    name_bn = models.CharField(_("name in Bangla"), max_length=80, blank=True)
    keywords = models.CharField(_("search words"), max_length=200, blank=True,
                                help_text=_("Other words people use, in English or Banglish, e.g. bua, kajer lok"))
    staffing = models.BooleanField(_("on the staff supply board"), default=False,
                                   help_text=_("Agencies post available staff and residents post needs (e.g. darwan)"))
    group = models.CharField(_("group"), max_length=12, choices=GROUPS)
    icon = models.CharField(max_length=20, default="wrench")
    request_fee = models.DecimalField(_("request fee (BDT)"), default=Decimal("200"), **MONEY)
    emergency_fee = models.DecimalField(_("emergency request fee (BDT)"), default=Decimal("500"), **MONEY)
    response_hours = models.PositiveSmallIntegerField(_("hours for shops to respond"), default=24)
    emergency_response_hours = models.PositiveSmallIntegerField(_("hours to respond to an emergency"), default=2)
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["group", "order", "name"]
        verbose_name_plural = _("service categories and fees")

    def __str__(self):
        return self.name

    @builtins.property
    def label(self):
        from django.utils.translation import get_language
        return self.name_bn if self.name_bn and (get_language() or "").startswith("bn") else self.name

    @builtins.property
    def meta(self):
        return catalog.meta(self.group)


class ProviderInfo(TimeStampedModel):
    """Shop, company or person details shown to residents."""

    TYPES = [("shop", _("Shop or business")), ("company", _("Company or agency")),
             ("individual", _("Individual (tutor, teacher, helper)"))]
    GENDERS = [("", _("Not shown")), ("female", _("Female")), ("male", _("Male"))]
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="provider_info")
    sectors = models.ManyToManyField(Sector, blank=True, verbose_name=_("sectors served"))
    hours = models.CharField(_("working hours"), max_length=120, default="Saturday to Thursday, 9 am to 8 pm")
    emergency = models.BooleanField(_("takes emergency jobs"), default=False)
    years = models.PositiveSmallIntegerField(_("years in business"), null=True, blank=True)
    team_size = models.PositiveSmallIntegerField(_("team size"), null=True, blank=True)
    shop_photo = models.ImageField(_("shop photo"), upload_to="services/shops/%Y/", blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True)
    review_count = models.PositiveIntegerField(default=0)
    jobs_done = models.PositiveIntegerField(default=0)
    avg_response_minutes = models.PositiveIntegerField(null=True, blank=True)
    provider_type = models.CharField(_("you are"), max_length=10, choices=TYPES, default="shop", db_index=True)
    gender = models.CharField(_("gender (individuals)"), max_length=6, choices=GENDERS, blank=True,
                              help_text=_("Many families ask for a female tutor or helper"))
    qualification = models.CharField(_("qualification or training"), max_length=160, blank=True,
                                     help_text=_("e.g. BSc in Physics, Dhaka University; Hafez, 10 years teaching"))


class ServiceOffering(TimeStampedModel):
    UNITS = [("job", _("per job")), ("hour", _("per hour")), ("item", _("per item")), ("sqft", _("per sq ft")),
             ("visit", _("per visit")), ("month", _("per month")), ("day", _("per day"))]
    provider = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="offerings")
    category = models.ForeignKey(ServiceCategory, on_delete=models.PROTECT, related_name="offerings")
    title = models.CharField(_("service"), max_length=120)
    price_from = models.DecimalField(_("guide price from (BDT)"), **MONEY)
    price_to = models.DecimalField(_("to (BDT)"), null=True, blank=True, **MONEY)
    unit = models.CharField(_("unit"), max_length=6, choices=UNITS, default="job")
    description = models.CharField(_("short description"), max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "title"]


class Technician(TimeStampedModel):
    provider = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="technicians")
    name = models.CharField(_("name"), max_length=100)
    phone = models.CharField(_("phone"), max_length=20)
    photo = models.ImageField(_("photo"), upload_to="services/technicians/%Y/", blank=True)
    licence_no = models.CharField(_("licence number"), max_length=60, blank=True)
    skills = models.CharField(_("skills"), max_length=160, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class MaintenanceContract(TimeStampedModel):
    """Yearly maintenance with scheduled visits (SRS SRV-13)."""

    class Status(models.TextChoices):
        PROPOSED = "proposed", _("Proposed")
        ACTIVE = "active", _("Active")
        ENDED = "ended", _("Ended")
        DECLINED = "declined", _("Declined")

    owner = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="maintenance_contracts")
    provider = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="provider_contracts")
    property = models.ForeignKey(Property, on_delete=models.PROTECT, null=True, blank=True)
    category = models.ForeignKey(ServiceCategory, on_delete=models.PROTECT)
    scope = models.TextField(_("what is covered"))
    visits_per_year = models.PositiveSmallIntegerField(_("visits per year"), default=4)
    yearly_price = models.DecimalField(_("yearly price (BDT, paid to the shop)"), **MONEY)
    start = models.DateField(_("start"))
    end = models.DateField(_("end"))
    next_visit = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PROPOSED)

    class Meta:
        ordering = ["-created_at"]


class ServiceRequest(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Waiting for fee")
        OPEN = "open", _("Sent to shops")
        QUOTED = "quoted", _("Quotes received")
        ACCEPTED = "accepted", _("Shop chosen")
        ON_THE_WAY = "on_the_way", _("Technician on the way")
        IN_PROGRESS = "in_progress", _("Work started")
        DONE = "done", _("Done, waiting for you")
        CONFIRMED = "confirmed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")
        EXPIRED = "expired", _("No response, fee refunded")

    FLOW = ["accepted", "on_the_way", "in_progress", "done", "confirmed"]
    SLOTS = [("morning", _("Morning (8–12)")), ("afternoon", _("Afternoon (12–4)")), ("evening", _("Evening (4–8)")),
             ("any", _("Any time"))]

    owner = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="service_requests")
    category = models.ForeignKey(ServiceCategory, on_delete=models.PROTECT, related_name="requests")
    property = models.ForeignKey(Property, null=True, blank=True, on_delete=models.SET_NULL, verbose_name=_("property"))
    sector = models.ForeignKey(Sector, on_delete=models.PROTECT, verbose_name=_("sector"))
    address = models.CharField(_("road, house and floor"), max_length=200,
                               help_text=_("Shown only to the shop you choose"))
    title = models.CharField(_("what is the problem"), max_length=140)
    description = models.TextField(_("details"), blank=True)
    preferred_date = models.DateField(_("preferred date"))
    preferred_slot = models.CharField(_("preferred time"), max_length=10, choices=SLOTS, default="any")
    emergency = models.BooleanField(_("emergency"), default=False)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    fee = models.DecimalField(_("request fee"), default=0, **MONEY)
    payment = models.ForeignKey("payments.Payment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    respond_by = models.DateTimeField(null=True, blank=True)
    chosen = models.ForeignKey(Profile, null=True, blank=True, on_delete=models.SET_NULL, related_name="won_requests")
    accepted_quote = models.OneToOneField("Quotation", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    technician = models.ForeignKey(Technician, null=True, blank=True, on_delete=models.SET_NULL)
    completion_code = models.CharField(max_length=6, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    warranty_until = models.DateField(null=True, blank=True)
    revisit_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="revisits")
    contract = models.ForeignKey(MaintenanceContract, null=True, blank=True, on_delete=models.SET_NULL, related_name="visits")
    cancel_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"#{self.pk} {self.title}"

    def get_absolute_url(self):
        return reverse("services:request", args=[self.pk])

    def save(self, *args, **kwargs):
        if not self.completion_code:
            self.completion_code = f"{secrets.randbelow(10000):04d}"
        super().save(*args, **kwargs)

    @builtins.property
    def tone(self):
        return {"open": "info", "quoted": "warn", "accepted": "info", "on_the_way": "info", "in_progress": "info",
                "done": "warn", "confirmed": "ok", "cancelled": "muted", "expired": "muted", "draft": "muted"}\
            .get(self.status, "muted")

    @builtins.property
    def step(self):
        return self.FLOW.index(self.status) if self.status in self.FLOW else -1

    @builtins.property
    def in_warranty(self):
        return bool(self.warranty_until and self.warranty_until >= timezone.localdate())


class RequestPhoto(models.Model):
    request = models.ForeignKey(ServiceRequest, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="services/requests/%Y/%m/")


class Invite(models.Model):
    """The request as one shop sees it."""

    class Status(models.TextChoices):
        SENT = "sent", _("New")
        DECLINED = "declined", _("Declined")
        QUOTED = "quoted", _("Quote sent")
        WON = "won", _("Chosen")
        LOST = "lost", _("Not chosen")

    request = models.ForeignKey(ServiceRequest, on_delete=models.CASCADE, related_name="invites")
    provider = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="service_invites")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SENT)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["request", "provider"], name="invite_once")]
        ordering = ["-created_at"]


class Quotation(TimeStampedModel):
    request = models.ForeignKey(ServiceRequest, on_delete=models.CASCADE, related_name="quotes")
    provider = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="service_quotes")
    amount = models.DecimalField(_("price for the job (BDT)"), **MONEY)
    visit_charge = models.DecimalField(_("visit charge if not done (BDT)"), default=0, **MONEY)
    details = models.TextField(_("what is included"), blank=True)
    arrival = models.CharField(_("when you can come"), max_length=120)
    warranty_days = models.PositiveSmallIntegerField(_("warranty (days)"), default=30)
    status = models.CharField(max_length=10, default="sent",
                              choices=[("sent", _("Sent")), ("accepted", _("Accepted")), ("rejected", _("Not chosen"))])

    class Meta:
        ordering = ["amount"]
        constraints = [models.UniqueConstraint(fields=["request", "provider"], name="one_quote_per_shop")]


class JobEvent(models.Model):
    request = models.ForeignKey(ServiceRequest, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=12)
    note = models.CharField(max_length=255, blank=True)
    by = models.ForeignKey(Profile, null=True, on_delete=models.SET_NULL)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at"]

    @builtins.property
    def status_label(self):
        return dict(ServiceRequest.Status.choices).get(self.status, self.status.replace("_", " ").capitalize())


class ServiceReview(TimeStampedModel):
    request = models.OneToOneField(ServiceRequest, on_delete=models.CASCADE, related_name="review")
    provider = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="service_reviews")
    author = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="+")
    overall = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    quality = models.PositiveSmallIntegerField(null=True, blank=True)
    timeliness = models.PositiveSmallIntegerField(null=True, blank=True)
    cost = models.PositiveSmallIntegerField(null=True, blank=True)
    conduct = models.PositiveSmallIntegerField(null=True, blank=True)
    text = models.TextField(blank=True)
    reply = models.TextField(blank=True)
    hidden = models.BooleanField(_("hidden by moderator"), default=False)

    class Meta:
        ordering = ["-created_at"]


SHIFTS = [("day", _("Day")), ("night", _("Night")), ("rotating", _("24 hours, in shifts")), ("live_in", _("Live-in")),
          ("part_time", _("Part time")), ("flexible", _("Flexible"))]


class StaffOffer(TimeStampedModel):
    """An agency (or person) posts staff ready to work, e.g. 6 trained darwans for night duty."""

    provider = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="staff_offers")
    category = models.ForeignKey(ServiceCategory, on_delete=models.PROTECT, related_name="staff_offers",
                                 limit_choices_to={"staffing": True})
    title = models.CharField(_("headline"), max_length=120, help_text=_("e.g. Trained night guards, many ex-army"))
    available = models.PositiveSmallIntegerField(_("people available now"), default=1)
    shift = models.CharField(_("shift"), max_length=10, choices=SHIFTS, default="flexible")
    min_experience = models.PositiveSmallIntegerField(_("experience at least (years)"), default=0)
    qualifications = models.CharField(_("qualifications"), max_length=255, blank=True,
                                      help_text=_("e.g. Police verified, SSC passed, fire safety training, height 5'6\" and above"))
    monthly_rate = models.DecimalField(_("monthly pay per person (BDT)"), null=True, blank=True, **MONEY)
    sectors = models.ManyToManyField(Sector, blank=True, verbose_name=_("sectors served"))
    note = models.TextField(_("more details"), max_length=800, blank=True)
    is_active = models.BooleanField(_("shown"), default=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("services:staff_offer", args=[self.pk])


class StaffNeed(TimeStampedModel):
    """A resident or building committee says what staff it needs; agencies answer by message."""

    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        FILLED = "filled", _("Filled")
        CLOSED = "closed", _("Closed")

    author = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="staff_needs")
    category = models.ForeignKey(ServiceCategory, on_delete=models.PROTECT, related_name="staff_needs",
                                 limit_choices_to={"staffing": True})
    count = models.PositiveSmallIntegerField(_("how many people"), default=1)
    shift = models.CharField(_("shift"), max_length=10, choices=SHIFTS, default="flexible")
    sector = models.ForeignKey(Sector, null=True, blank=True, on_delete=models.SET_NULL, verbose_name=_("sector"))
    requirements = models.CharField(_("requirements"), max_length=255, blank=True,
                                    help_text=_("e.g. Ex-army preferred, can read and write, no smoking"))
    budget = models.DecimalField(_("monthly pay per person up to (BDT)"), null=True, blank=True, **MONEY)
    start_on = models.DateField(_("start from"), null=True, blank=True)
    note = models.TextField(_("more details"), max_length=800, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN, db_index=True)
    expires_on = models.DateField(_("show until"))

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @builtins.property
    def title(self):
        from django.utils.translation import gettext
        return gettext("%(n)s %(what)s needed") % {"n": self.count, "what": self.category.label}

    def get_absolute_url(self):
        return reverse("services:staff_need", args=[self.pk])
