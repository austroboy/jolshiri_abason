import builtins
import secrets
from datetime import time
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile
from core.models import TimeStampedModel
from listings.models import Property

MONEY = {"max_digits": 12, "decimal_places": 2}
PCT = {"max_digits": 5, "decimal_places": 2, "validators": [MinValueValidator(0), MaxValueValidator(100)]}


class StaySetting(TimeStampedModel):
    """Rules for the stay business, set by the Authority (SRS 15.1)."""

    commission_pct = models.DecimalField(_("platform commission (%)"), default=Decimal("10"), **PCT)
    gateway_charge_bearer = models.CharField(_("who bears the gateway charge"), max_length=10, default="platform",
                                             choices=[("platform", _("Platform")), ("host", _("Host"))])
    hold_minutes = models.PositiveSmallIntegerField(_("dates held during payment (minutes)"), default=15)
    release_hours = models.PositiveSmallIntegerField(_("host share released after check-in (hours)"), default=24)
    deposit_claim_days = models.PositiveSmallIntegerField(_("days for a damage claim after check-out"), default=3)
    review_days = models.PositiveSmallIntegerField(_("days to write a review"), default=14)
    host_cancel_penalty_pct = models.DecimalField(_("host cancellation penalty (% of stay)"), default=Decimal("10"), **PCT)
    payout_cooling_hours = models.PositiveSmallIntegerField(_("hold payouts after a bank change (hours)"), default=72)

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]

    def __str__(self):
        return "Stay rules"


class Amenity(models.Model):
    GROUPS = [("basic", _("Basics")), ("comfort", _("Comfort")), ("kitchen", _("Kitchen")), ("safety", _("Safety")),
              ("building", _("Building"))]
    name = models.CharField(max_length=60, unique=True)
    group = models.CharField(max_length=12, choices=GROUPS, default="basic")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["group", "order", "name"]

    def __str__(self):
        return self.name


class CancellationPolicy(models.TextChoices):
    FLEXIBLE = "flexible", _("Flexible")
    MODERATE = "moderate", _("Moderate")
    STRICT = "strict", _("Strict")


# (days before check-in, percent of stay refunded), checked from the top (SRS STG-06).
POLICY_RULES = {
    "flexible": [(1, 100), (0, 50)],
    "moderate": [(5, 100), (1, 50), (0, 0)],
    "strict": [(7, 50), (0, 0)],
}
POLICY_TEXT = {
    "flexible": _("Full refund up to 1 day before arrival; 50% after that."),
    "moderate": _("Full refund up to 5 days before arrival; 50% up to 1 day before; no refund after that."),
    "strict": _("50% refund up to 7 days before arrival; no refund after that."),
}


class StayListing(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        IN_REVIEW = "in_review", _("In review")
        ACTIVE = "active", _("Listed")
        PAUSED = "paused", _("Paused")
        REJECTED = "rejected", _("Rejected")

    SPACE = [("entire", _("Entire flat")), ("room", _("Private room"))]

    host = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="stay_listings")
    co_host = models.ForeignKey(Profile, null=True, blank=True, on_delete=models.SET_NULL, related_name="cohosted_stays",
                                verbose_name=_("co-host or caretaker"))
    property = models.ForeignKey(Property, on_delete=models.PROTECT, related_name="stay_listings")
    title = models.CharField(_("title"), max_length=120)
    description = models.TextField(_("description"))
    space = models.CharField(_("what guests get"), max_length=8, choices=SPACE, default="entire")
    units = models.PositiveSmallIntegerField(_("identical units"), default=1,
                                             help_text=_("For several flats of the same type in one building"))
    max_guests = models.PositiveSmallIntegerField(_("maximum guests"), default=4)
    bedrooms = models.PositiveSmallIntegerField(_("bedrooms"), default=2)
    beds = models.PositiveSmallIntegerField(_("beds"), default=2)
    bathrooms = models.PositiveSmallIntegerField(_("bathrooms"), default=2)
    amenities = models.ManyToManyField(Amenity, blank=True, verbose_name=_("facilities"))
    house_rules = models.TextField(_("house rules"), blank=True,
                                   default="No smoking inside.\nNo parties or events.\nQuiet hours 10 pm to 7 am.")
    nearby = models.TextField(_("nearby"), blank=True)
    semi_notice = models.TextField(_("notice for a semi-complete building"), blank=True,
                                   help_text=_("Lift, gas, noise or construction hours guests should know about"))
    checkin_time = models.TimeField(_("check-in from"), default=time(14, 0))
    checkout_time = models.TimeField(_("check-out by"), default=time(12, 0))
    base_price = models.DecimalField(_("price per night (BDT)"), **MONEY)
    weekend_price = models.DecimalField(_("Friday and Saturday price (BDT)"), null=True, blank=True, **MONEY)
    weekly_discount = models.DecimalField(_("weekly discount (%), 7+ nights"), default=Decimal("0"), **PCT)
    monthly_discount = models.DecimalField(_("monthly discount (%), 28+ nights"), default=Decimal("0"), **PCT)
    cleaning_fee = models.DecimalField(_("cleaning fee (BDT)"), default=Decimal("0"), **MONEY)
    extra_guest_fee = models.DecimalField(_("extra guest fee per night (BDT)"), default=Decimal("0"), **MONEY)
    extra_guest_after = models.PositiveSmallIntegerField(_("extra fee after this many guests"), default=2)
    security_deposit = models.DecimalField(_("refundable security deposit (BDT)"), default=Decimal("0"), **MONEY)
    min_nights = models.PositiveSmallIntegerField(_("minimum nights"), default=1)
    max_nights = models.PositiveSmallIntegerField(_("maximum nights"), default=30)
    advance_notice_days = models.PositiveSmallIntegerField(_("book at least this many days ahead"), default=0)
    prep_days = models.PositiveSmallIntegerField(_("days kept free between stays for cleaning"), default=0)
    instant_book = models.BooleanField(_("instant booking"), default=True,
                                       help_text=_("If off, you accept each request within the time below"))
    approval_hours = models.PositiveSmallIntegerField(_("hours to answer a request"), default=24)
    cancellation_policy = models.CharField(_("cancellation policy"), max_length=10, choices=CancellationPolicy.choices,
                                           default=CancellationPolicy.MODERATE)
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    review_note = models.CharField(max_length=255, blank=True)
    ical_token = models.CharField(max_length=40, default=secrets.token_urlsafe, editable=False)
    ical_import_url = models.URLField(_("calendar link from another site (iCal)"), blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True)
    review_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        permissions = [("review_stay", "Can approve stay listings"), ("manage_payouts", "Can prepare host payouts"),
                       ("approve_payouts", "Can approve host payouts"), ("view_guest_register", "Can see the guest register")]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("stays:detail", args=[self.pk])

    @builtins.property
    def sector(self):
        return self.property.sector

    @builtins.property
    def cover(self):
        ph = list(self.photos.all())
        return ph[0] if ph else self.property.cover

    @builtins.property
    def policy_text(self):
        return POLICY_TEXT[self.cancellation_policy]

    @builtins.property
    def is_semi(self):
        return self.property.completion == Property.Completion.SEMI

    @builtins.property
    def status_tone(self):
        return {"active": "ok", "in_review": "info", "paused": "warn", "rejected": "bad"}.get(self.status, "muted")


class StayPhoto(models.Model):
    listing = models.ForeignKey(StayListing, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="stays/%Y/%m/")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]


class SeasonalPrice(models.Model):
    listing = models.ForeignKey(StayListing, on_delete=models.CASCADE, related_name="seasons")
    name = models.CharField(_("name"), max_length=60, help_text=_("For example Eid holidays"))
    start = models.DateField(_("from"))
    end = models.DateField(_("to (inclusive)"))
    price = models.DecimalField(_("price per night (BDT)"), **MONEY)

    class Meta:
        ordering = ["start"]


class BlockedDate(models.Model):
    listing = models.ForeignKey(StayListing, on_delete=models.CASCADE, related_name="blocks")
    start = models.DateField(_("from"))
    end = models.DateField(_("until (not included)"))
    reason = models.CharField(_("note"), max_length=100, blank=True)
    source = models.CharField(max_length=10, default="host")

    class Meta:
        ordering = ["start"]


class Booking(TimeStampedModel):
    class Status(models.TextChoices):
        HELD = "held", _("Waiting for payment")
        REQUESTED = "requested", _("Waiting for host")
        CONFIRMED = "confirmed", _("Confirmed")
        CHECKED_IN = "checked_in", _("Checked in")
        COMPLETED = "completed", _("Completed")
        CANCELLED_GUEST = "cancelled_guest", _("Cancelled by guest")
        CANCELLED_HOST = "cancelled_host", _("Cancelled by host")
        DECLINED = "declined", _("Declined")
        EXPIRED = "expired", _("Expired")

    ACTIVE = ("held", "requested", "confirmed", "checked_in")

    code = models.CharField(max_length=10, unique=True, editable=False)
    listing = models.ForeignKey(StayListing, on_delete=models.PROTECT, related_name="bookings")
    guest = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="stay_bookings")
    check_in = models.DateField(_("check-in"))
    check_out = models.DateField(_("check-out"))
    guests = models.PositiveSmallIntegerField(_("guests"), default=1)
    message = models.TextField(_("message to host"), blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.HELD, db_index=True)
    hold_expires_at = models.DateTimeField(null=True, blank=True)
    respond_by = models.DateTimeField(null=True, blank=True)
    # price, fixed at booking time
    nights = models.PositiveSmallIntegerField(default=1)
    nightly_total = models.DecimalField(**MONEY, default=0)
    discount = models.DecimalField(**MONEY, default=0)
    cleaning_fee = models.DecimalField(**MONEY, default=0)
    extra_guest_total = models.DecimalField(**MONEY, default=0)
    stay_total = models.DecimalField(_("stay total"), **MONEY, default=0)
    deposit = models.DecimalField(_("security deposit"), **MONEY, default=0)
    total_paid = models.DecimalField(_("paid now"), **MONEY, default=0)
    commission_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    cancellation_policy = models.CharField(max_length=10, choices=CancellationPolicy.choices)
    payment = models.ForeignKey("payments.Payment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # outcome
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)
    refund_amount = models.DecimalField(**MONEY, default=0)
    kept_stay_amount = models.DecimalField(_("stay amount kept after cancellation"), **MONEY, default=0)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(_("host share released"), null=True, blank=True)
    deposit_status = models.CharField(max_length=10, default="held",
                                      choices=[("none", "None"), ("held", "Held"), ("claimed", "Claimed"),
                                               ("returned", "Returned"), ("settled", "Settled")])
    deposit_claim = models.DecimalField(**MONEY, default=0)
    deposit_claim_reason = models.TextField(blank=True)
    deposit_claim_photo = models.ImageField(upload_to="stays/claims/%Y/%m/", blank=True)
    deposit_to_host = models.DecimalField(**MONEY, default=0)
    payout = models.ForeignKey("Payout", null=True, blank=True, on_delete=models.SET_NULL, related_name="bookings")

    class Meta:
        ordering = ["-check_in"]
        indexes = [models.Index(fields=["listing", "check_in", "check_out", "status"])]

    def __str__(self):
        return f"{self.code} · {self.listing.title}"

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = "ST" + secrets.token_hex(3).upper()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("stays:booking", args=[self.pk])

    @builtins.property
    def commission(self):
        base = self.kept_stay_amount if self.status in ("cancelled_guest",) else self.stay_total
        if self.status in ("cancelled_host", "declined", "expired"):
            return Decimal("0")
        return (base * self.commission_pct / Decimal(100)).quantize(Decimal("0.01"))

    @builtins.property
    def host_share(self):
        """What the host earns from the stay (plus any approved deposit claim)."""
        if self.status in ("cancelled_host", "declined", "expired", "held"):
            return Decimal("0")
        base = self.kept_stay_amount if self.status == "cancelled_guest" else self.stay_total
        return base - self.commission + self.deposit_to_host

    @builtins.property
    def tone(self):
        return {"confirmed": "ok", "checked_in": "ok", "completed": "muted", "requested": "info", "held": "warn",
                "cancelled_guest": "bad", "cancelled_host": "bad", "declined": "bad", "expired": "muted"}\
            .get(self.status, "muted")

    @builtins.property
    def is_upcoming(self):
        return self.status in ("confirmed", "requested") and self.check_in >= timezone.localdate()

    @builtins.property
    def checkin_dt(self):
        from datetime import datetime
        return timezone.make_aware(datetime.combine(self.check_in, self.listing.checkin_time))


class BookingGuest(models.Model):
    """Every adult guest is recorded before check-in (SRS STY-11)."""

    ID_TYPES = [("nid", _("National ID")), ("passport", _("Passport")), ("birth", _("Birth certificate (under 18)"))]
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="guest_list")
    full_name = models.CharField(_("full name"), max_length=120)
    id_type = models.CharField(_("ID type"), max_length=10, choices=ID_TYPES, default="nid")
    id_number = models.CharField(_("ID number"), max_length=40)
    nationality = models.CharField(_("nationality"), max_length=40, default="Bangladeshi")
    visa_number = models.CharField(_("visa number (foreign guests)"), max_length=40, blank=True)
    phone = models.CharField(_("phone"), max_length=20, blank=True)


class StayIssue(TimeStampedModel):
    """'Report a problem' during a stay (SRS STG-15)."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="issues")
    reported_by = models.ForeignKey(Profile, on_delete=models.PROTECT)
    text = models.TextField()
    urgent = models.BooleanField(default=False)
    resolved = models.BooleanField(default=False)


class StayReview(TimeStampedModel):
    """Both sides review; shown together or after the review window (SRS REV-02)."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="reviews")
    author = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="+")
    about_host = models.BooleanField(default=True)
    overall = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    cleanliness = models.PositiveSmallIntegerField(null=True, blank=True)
    accuracy = models.PositiveSmallIntegerField(null=True, blank=True)
    location = models.PositiveSmallIntegerField(null=True, blank=True)
    communication = models.PositiveSmallIntegerField(null=True, blank=True)
    value = models.PositiveSmallIntegerField(null=True, blank=True)
    text = models.TextField(blank=True)
    reply = models.TextField(blank=True)
    published = models.BooleanField(default=False)
    hidden = models.BooleanField(_("hidden by moderator"), default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["booking", "author"], name="one_review_each")]
        ordering = ["-created_at"]


class PayoutAccount(TimeStampedModel):
    METHODS = [("bank", _("Bank account")), ("bkash", "bKash"), ("nagad", "Nagad"), ("rocket", "Rocket")]
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="payout_account")
    method = models.CharField(_("paid to"), max_length=8, choices=METHODS, default="bank")
    account_name = models.CharField(_("account name"), max_length=120)
    account_number = models.CharField(_("account or wallet number"), max_length=40)
    bank_name = models.CharField(_("bank"), max_length=80, blank=True)
    branch = models.CharField(_("branch"), max_length=80, blank=True)
    routing_number = models.CharField(_("routing number"), max_length=20, blank=True)
    name_checked = models.BooleanField(_("name checked against identity"), default=False)
    changed_at = models.DateTimeField(default=timezone.now)

    @builtins.property
    def in_cooling(self):
        hours = StaySetting.load().payout_cooling_hours
        return (timezone.now() - self.changed_at).total_seconds() < hours * 3600

    @builtins.property
    def masked(self):
        n = self.account_number
        return ("•" * max(0, len(n) - 4)) + n[-4:]


class Payout(TimeStampedModel):
    """Money paid to a host, prepared by one person and approved by another (SRS PAY-11)."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Waiting for approval")
        APPROVED = "approved", _("Approved, to be paid")
        PAID = "paid", _("Paid")
        CANCELLED = "cancelled", _("Cancelled")

    host = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="payouts")
    amount = models.DecimalField(**MONEY)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    account_snapshot = models.JSONField(default=dict)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    reference = models.CharField(_("transfer reference"), max_length=80, blank=True)
    penalty_deducted = models.DecimalField(**MONEY, default=0)

    class Meta:
        ordering = ["-created_at"]


class HostPenalty(TimeStampedModel):
    host = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="stay_penalties")
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT)
    amount = models.DecimalField(**MONEY)
    settled_in = models.ForeignKey(Payout, null=True, blank=True, on_delete=models.SET_NULL)
