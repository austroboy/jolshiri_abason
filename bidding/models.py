import builtins
import os
import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile
from core.models import TimeStampedModel
from core.storage import private_storage
from core.validators import doc_extension, doc_size
from listings.models import Property

MONEY = {"max_digits": 14, "decimal_places": 2}


def private_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"bidding/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}"


def public_path(instance, filename):
    return f"bidding/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.jpg"


class DeveloperInfo(TimeStampedModel):
    """Extra company details shown on a developer's profile (SRS BID-14)."""

    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="developer_info")
    does_construction = models.BooleanField(_("construction and joint venture"), default=True)
    does_interior = models.BooleanField(_("interior work"), default=False)
    established_year = models.PositiveSmallIntegerField(_("established"), null=True, blank=True)
    team_size = models.PositiveIntegerField(_("team size"), null=True, blank=True)
    completed_projects = models.PositiveIntegerField(_("completed projects"), default=0)
    machinery = models.TextField(_("machinery and equipment"), blank=True)
    memberships = models.CharField(_("memberships"), max_length=200, blank=True, help_text=_("For example REHAB, RAJUK"))

    def __str__(self):
        return str(self.profile)


class PortfolioProject(TimeStampedModel):
    developer = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="portfolio")
    title = models.CharField(_("project name"), max_length=140)
    kind = models.CharField(_("type"), max_length=12, choices=[("construction", _("Construction")),
                                                               ("interior", _("Interior"))], default="construction")
    location = models.CharField(_("location"), max_length=120, blank=True)
    year = models.PositiveSmallIntegerField(_("year completed"), null=True, blank=True)
    floors = models.PositiveSmallIntegerField(_("floors"), null=True, blank=True)
    area_sqft = models.PositiveIntegerField(_("area (sq ft)"), null=True, blank=True)
    description = models.TextField(_("description"), blank=True)
    image = models.ImageField(_("photo"), upload_to=public_path, blank=True)

    class Meta:
        ordering = ["-year", "-created_at"]


class Tender(TimeStampedModel):
    class Kind(models.TextChoices):
        DEVELOPMENT = "development", _("Construction or joint venture")
        INTERIOR = "interior", _("Interior work")

    class Arrangement(models.TextChoices):
        CONSTRUCTION = "construction", _("Construction contract")
        JV = "jv", _("Joint venture")
        BOTH = "both", _("Either")

    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        IN_REVIEW = "in_review", _("In review")
        OPEN = "open", _("Open for bids")
        CLOSED = "closed", _("Closed")
        BAFO = "bafo", _("Best and final offers")
        AWARDED = "awarded", _("Awarded")
        CANCELLED = "cancelled", _("Cancelled")

    owner = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="tenders")
    property = models.ForeignKey(Property, on_delete=models.PROTECT, related_name="tenders")
    kind = models.CharField(_("tender type"), max_length=12, choices=Kind.choices)
    title = models.CharField(_("title"), max_length=140)
    scope = models.TextField(_("scope of work"), help_text=_("What you want built or done, and any conditions."))
    arrangement = models.CharField(_("arrangement wanted"), max_length=12, choices=Arrangement.choices,
                                   default=Arrangement.BOTH)
    expected_amount = models.DecimalField(_("expected amount or budget (BDT)"), null=True, blank=True, **MONEY)
    expected_owner_share = models.DecimalField(_("expected owner share (%)"), max_digits=5, decimal_places=2,
                                               null=True, blank=True)
    floors_wanted = models.PositiveSmallIntegerField(_("floors wanted"), null=True, blank=True)
    # interior
    rooms = models.CharField(_("rooms"), max_length=200, blank=True, help_text=_("For example living, dining, 3 bedrooms, kitchen"))
    area_sqft = models.PositiveIntegerField(_("area (sq ft)"), null=True, blank=True)
    style = models.CharField(_("style"), max_length=120, blank=True)
    budget_max = models.DecimalField(_("maximum budget (BDT)"), null=True, blank=True, **MONEY)
    start_by = models.DateField(_("work to start by"), null=True, blank=True)
    # timing and rules
    opens_at = models.DateTimeField(_("opens"), null=True, blank=True)
    closes_at = models.DateTimeField(_("closes"))
    seal_prices_from_owner = models.BooleanField(
        _("hide prices from me until closing"), default=True,
        help_text=_("Recommended. You see how many bids arrived, but not the prices, until the tender closes."))
    invite_only = models.BooleanField(_("invited companies only"), default=False)
    invited = models.ManyToManyField(Profile, blank=True, related_name="tender_invitations",
                                     limit_choices_to={"kind": "developer"})
    status = models.CharField(_("status"), max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    bafo_deadline = models.DateTimeField(_("final offers due"), null=True, blank=True)
    awarded_bid = models.OneToOneField("Bid", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    awarded_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(_("reason for cancelling"), max_length=255, blank=True)
    review_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [("review_tender", "Can review tenders")]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("bidding:tender", args=[self.pk])

    def refresh_state(self, save=True):
        """Close an open tender whose time has passed, and end an expired BAFO round."""
        now = timezone.now()
        changed = False
        if self.status == self.Status.OPEN and self.closes_at <= now:
            self.status = self.Status.CLOSED
            changed = True
        if self.status == self.Status.BAFO and self.bafo_deadline and self.bafo_deadline <= now:
            self.status = self.Status.CLOSED
            changed = True
        if changed and save:
            Tender.objects.filter(pk=self.pk).update(status=self.status)
        return self

    @builtins.property
    def is_open(self):
        return self.status == self.Status.OPEN and self.closes_at > timezone.now()

    @builtins.property
    def prices_visible_to_owner(self):
        return not self.seal_prices_from_owner or self.status not in (self.Status.OPEN, self.Status.DRAFT,
                                                                      self.Status.IN_REVIEW)

    @builtins.property
    def status_tone(self):
        return {"open": "ok", "bafo": "info", "closed": "warn", "awarded": "ok", "cancelled": "muted",
                "in_review": "info", "draft": "muted"}.get(self.status, "muted")

    @builtins.property
    def time_left(self):
        if self.status != self.Status.OPEN:
            return None
        return self.closes_at - timezone.now()

    def live_bids(self):
        return self.bids.exclude(status=Bid.Status.WITHDRAWN)


class TenderQuestion(TimeStampedModel):
    """Questions from bidders. Answers are shown to every bidder, without the asker's name (SRS BID-10)."""

    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name="questions")
    asked_by = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="+")
    question = models.TextField(_("question"))
    answer = models.TextField(_("answer"), blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]


class Bid(TimeStampedModel):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", _("Submitted")
        SHORTLISTED = "shortlisted", _("Shortlisted")
        AWARDED = "awarded", _("Awarded")
        NOT_SELECTED = "not_selected", _("Not selected")
        WITHDRAWN = "withdrawn", _("Withdrawn")

    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name="bids")
    developer = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="bids")
    status = models.CharField(_("status"), max_length=14, choices=Status.choices, default=Status.SUBMITTED, db_index=True)
    version = models.PositiveSmallIntegerField(default=1)
    is_final_offer = models.BooleanField(_("best and final offer"), default=False)
    arrangement = models.CharField(_("arrangement"), max_length=12,
                                   choices=[("construction", _("Construction contract")), ("jv", _("Joint venture")),
                                            ("interior", _("Interior"))])
    # construction or interior
    total_price = models.DecimalField(_("total price (BDT)"), null=True, blank=True, **MONEY)
    rate_per_sqft = models.DecimalField(_("rate per sq ft (BDT)"), max_digits=10, decimal_places=2, null=True, blank=True)
    duration_months = models.PositiveSmallIntegerField(_("duration (months)"), null=True, blank=True)
    payment_stages = models.TextField(_("payment stages"), blank=True,
                                      help_text=_("One stage per line, e.g. 20% on signing"))
    specification = models.TextField(_("specification and materials"), blank=True)
    warranty_months = models.PositiveSmallIntegerField(_("warranty (months)"), null=True, blank=True)
    # joint venture
    owner_share_pct = models.DecimalField(_("owner's share (%)"), max_digits=5, decimal_places=2, null=True, blank=True)
    signing_money = models.DecimalField(_("signing money (BDT)"), null=True, blank=True, **MONEY)
    flats_to_owner = models.PositiveSmallIntegerField(_("flats to owner"), null=True, blank=True)
    flat_size_sqft = models.PositiveIntegerField(_("flat size (sq ft)"), null=True, blank=True)
    floors_offered = models.PositiveSmallIntegerField(_("floors to build"), null=True, blank=True)
    handover_months = models.PositiveSmallIntegerField(_("handover in (months)"), null=True, blank=True)
    delay_penalty_month = models.DecimalField(_("delay penalty per month (BDT)"), null=True, blank=True, **MONEY)
    interim_rent = models.BooleanField(_("rent paid to owner during construction"), default=False)
    # interior lines
    items = models.JSONField(_("itemised quotation"), default=list, blank=True)
    note = models.TextField(_("cover note"), blank=True)
    attachment = models.FileField(_("proposal file (PDF)"), storage=private_storage, upload_to=private_path, blank=True,
                                  validators=[doc_extension, doc_size])
    submitted_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-submitted_at"]
        constraints = [models.UniqueConstraint(fields=["tender", "developer"], name="one_bid_per_developer")]

    def __str__(self):
        return f"Bid by {self.developer} on {self.tender}"

    @builtins.property
    def headline(self):
        """The number most owners compare first."""
        if self.arrangement == "jv":
            return self.owner_share_pct
        return self.total_price

    @builtins.property
    def dev_share(self):
        return Decimal(100) - self.owner_share_pct if self.owner_share_pct is not None else None

    @builtins.property
    def status_tone(self):
        return {"submitted": "info", "shortlisted": "warn", "awarded": "ok", "not_selected": "muted",
                "withdrawn": "muted"}.get(self.status, "muted")

    @builtins.property
    def items_total(self):
        total = Decimal("0")
        for it in self.items or []:
            try:
                total += Decimal(str(it.get("qty", 0))) * Decimal(str(it.get("rate", 0)))
            except Exception:
                pass
        return total


class BidRevision(models.Model):
    """Every earlier version of a bid is kept (SRS BID-07)."""

    bid = models.ForeignKey(Bid, on_delete=models.CASCADE, related_name="revisions")
    version = models.PositiveSmallIntegerField()
    data = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]


class Project(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", _("In progress")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")

    tender = models.OneToOneField(Tender, on_delete=models.PROTECT, related_name="project")
    bid = models.OneToOneField(Bid, on_delete=models.PROTECT, related_name="project")
    owner = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="owned_projects")
    developer = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="dev_projects")
    title = models.CharField(max_length=140)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    start_date = models.DateField(_("start date"), null=True, blank=True)
    planned_finish = models.DateField(_("planned finish"), null=True, blank=True)
    handover_date = models.DateField(_("handover date"), null=True, blank=True)
    defect_list = models.TextField(_("defects at handover"), blank=True)
    agreement = models.FileField(_("signed agreement"), storage=private_storage, upload_to=private_path, blank=True,
                                 validators=[doc_extension, doc_size])

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("bidding:project", args=[self.pk])

    @builtins.property
    def progress(self):
        ms = list(self.milestones.all())
        if not ms:
            return 0
        return round(100 * sum(1 for m in ms if m.status == "accepted") / len(ms))

    def party(self, profile):
        return profile and profile.pk in (self.owner_id, self.developer_id)


class Milestone(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("Not started")
        SUBMITTED = "submitted", _("Done, waiting for owner")
        ACCEPTED = "accepted", _("Accepted")
        QUERIED = "queried", _("Queried by owner")

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="milestones")
    title = models.CharField(_("milestone"), max_length=120)
    due_date = models.DateField(_("due"), null=True, blank=True)
    payment_due = models.CharField(_("payment due at this stage"), max_length=80, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    owner_comment = models.CharField(max_length=255, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    @builtins.property
    def is_late(self):
        return self.status != "accepted" and self.due_date and self.due_date < timezone.localdate()

    @builtins.property
    def tone(self):
        if self.is_late:
            return "bad"
        return {"accepted": "ok", "submitted": "info", "queried": "warn"}.get(self.status, "muted")


class ProgressPost(TimeStampedModel):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="posts")
    milestone = models.ForeignKey(Milestone, null=True, blank=True, on_delete=models.SET_NULL, related_name="posts")
    author = models.ForeignKey(Profile, on_delete=models.PROTECT)
    text = models.TextField(_("update"))
    photo = models.ImageField(_("photo"), upload_to=public_path, blank=True)

    class Meta:
        ordering = ["-created_at"]


class Variation(TimeStampedModel):
    """Change to scope, price or time; needs both sides (SRS PRJ-06)."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Waiting")
        ACCEPTED = "accepted", _("Accepted")
        DECLINED = "declined", _("Declined")

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="variations")
    requested_by = models.ForeignKey(Profile, on_delete=models.PROTECT)
    description = models.TextField(_("what changes"))
    price_change = models.DecimalField(_("price change (BDT, + or −)"), default=Decimal("0"), **MONEY)
    days_change = models.IntegerField(_("time change (days, + or −)"), default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_at = models.DateTimeField(null=True, blank=True)


class OffPlatformPayment(TimeStampedModel):
    """Payments made directly between the parties, recorded for reference only (SRS PRJ-04)."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="offline_payments")
    milestone = models.ForeignKey(Milestone, null=True, blank=True, on_delete=models.SET_NULL)
    amount = models.DecimalField(_("amount (BDT)"), **MONEY)
    paid_on = models.DateField(_("date"))
    reference = models.CharField(_("cheque or transfer reference"), max_length=80, blank=True)
    recorded_by = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="+")
    confirmed_by_other = models.BooleanField(default=False)

    class Meta:
        ordering = ["-paid_on"]


class SiteVisit(TimeStampedModel):
    """A request to see a property (SRS VIS-01)."""

    class Status(models.TextChoices):
        REQUESTED = "requested", _("Requested")
        ACCEPTED = "accepted", _("Accepted")
        RESCHEDULED = "rescheduled", _("New time proposed")
        DECLINED = "declined", _("Declined")
        CANCELLED = "cancelled", _("Cancelled")
        DONE = "done", _("Done")

    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="visits")
    visitor = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="visits")
    when = models.DateTimeField(_("date and time"))
    people = models.PositiveSmallIntegerField(_("number of people"), default=1)
    note = models.CharField(_("note"), max_length=255, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    owner_note = models.CharField(_("owner's note"), max_length=255, blank=True)
    representative = models.CharField(_("who will meet the visitor"), max_length=120, blank=True)
    feedback = models.CharField(_("visitor feedback"), max_length=255, blank=True)

    class Meta:
        ordering = ["when"]

    @builtins.property
    def tone(self):
        return {"accepted": "ok", "requested": "info", "rescheduled": "warn", "declined": "bad",
                "cancelled": "muted", "done": "muted"}.get(self.status, "muted")
