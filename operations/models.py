"""Support, disputes, moderation, audit, gate passes and site content (SRS sections 18-21)."""
import builtins
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile
from core.models import TimeStampedModel
from core.storage import private_storage

MONEY = {"max_digits": 12, "decimal_places": 2}
SLA_HOURS = {"urgent": 4, "high": 24, "normal": 48, "low": 72}


class Ticket(TimeStampedModel):
    """A support request or a dispute between two members."""

    class Kind(models.TextChoices):
        SUPPORT = "support", _("Support request")
        DISPUTE = "dispute", _("Dispute")

    class Category(models.TextChoices):
        ACCOUNT = "account", _("Account and verification")
        PAYMENT = "payment", _("Payment or refund")
        LISTING = "listing", _("Property listing")
        TENDER = "tender", _("Tender or project")
        STAY = "stay", _("Short stay")
        SERVICE = "service", _("Home service")
        GATE = "gate", _("Gate and security")
        TECHNICAL = "technical", _("Website problem")
        OTHER = "other", _("Other")

    class Priority(models.TextChoices):
        LOW = "low", _("Low")
        NORMAL = "normal", _("Normal")
        HIGH = "high", _("High")
        URGENT = "urgent", _("Urgent")

    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        IN_PROGRESS = "in_progress", _("Being handled")
        WAITING = "waiting", _("Waiting for your reply")
        RESOLVED = "resolved", _("Resolved")
        CLOSED = "closed", _("Closed")

    ACTIVE = ("open", "in_progress", "waiting")

    number = models.CharField(max_length=20, unique=True, editable=False)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.SUPPORT)
    category = models.CharField(_("topic"), max_length=12, choices=Category.choices, default=Category.OTHER)
    subject = models.CharField(_("subject"), max_length=160)
    raised_by = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="tickets")
    against = models.ForeignKey(Profile, null=True, blank=True, on_delete=models.PROTECT, related_name="disputes_against",
                                verbose_name=_("other party"))
    related_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.SET_NULL)
    related_id = models.PositiveBigIntegerField(null=True, blank=True)
    related = GenericForeignKey("related_type", "related_id")
    related_label = models.CharField(max_length=200, blank=True)
    related_url = models.CharField(max_length=300, blank=True)
    payment = models.ForeignKey("payments.Payment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    amount_claimed = models.DecimalField(_("amount claimed (BDT)"), null=True, blank=True, **MONEY)
    priority = models.CharField(_("priority"), max_length=8, choices=Priority.choices, default=Priority.NORMAL)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN, db_index=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="assigned_tickets")
    due_at = models.DateTimeField(null=True, blank=True)
    first_response_at = models.DateTimeField(null=True, blank=True)
    resolution = models.TextField(_("decision or answer"), blank=True)
    refund_amount = models.DecimalField(_("refund given (BDT)"), default=0, **MONEY)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    satisfaction = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [("handle_ticket", "Can answer support tickets"), ("decide_dispute", "Can decide disputes"),
                       ("view_ops_dashboard", "Can see the operations dashboard")]

    def __str__(self):
        return f"{self.number} · {self.subject}"

    def save(self, *args, **kwargs):
        if not self.number:
            prefix = "D" if self.kind == self.Kind.DISPUTE else "T"
            today = timezone.localdate()
            n = Ticket.objects.filter(created_at__date__year=today.year, created_at__date__month=today.month).count() + 1
            while True:
                num = f"{prefix}{today:%y%m}-{n:04d}"
                if not Ticket.objects.filter(number=num).exists():
                    break
                n += 1
            self.number = num
        if not self.due_at:
            self.due_at = timezone.now() + timedelta(hours=SLA_HOURS.get(self.priority, 48))
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("operations:ticket", args=[self.pk])

    @builtins.property
    def is_active(self):
        return self.status in self.ACTIVE

    @builtins.property
    def overdue(self):
        return self.is_active and self.due_at and self.due_at < timezone.now()

    @builtins.property
    def tone(self):
        return {"open": "info", "in_progress": "info", "waiting": "warn", "resolved": "ok", "closed": "muted"}[self.status]


class TicketMessage(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    from_staff = models.BooleanField(default=False)
    internal = models.BooleanField(_("staff note, not shown to members"), default=False)
    body = models.TextField(_("message"))
    attachment = models.FileField(_("attachment"), storage=private_storage, upload_to="tickets/%Y/%m/", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class ContentReport(TimeStampedModel):
    """A member flags a listing, review, shop or profile (SRS MOD-01..MOD-06)."""

    class Reason(models.TextChoices):
        FALSE = "false", _("False or misleading information")
        FRAUD = "fraud", _("Looks like a scam")
        NOT_OWNER = "not_owner", _("Posted by someone who is not the owner")
        OFFENSIVE = "offensive", _("Offensive or abusive")
        CONTACT = "contact", _("Phone numbers or links in public text")
        SECURITY = "security", _("Shows security installations")
        DUPLICATE = "duplicate", _("Duplicate")
        OTHER = "other", _("Something else")

    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        ACTIONED = "actioned", _("Action taken")
        DISMISSED = "dismissed", _("No action needed")

    reporter = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="content_reports")
    target_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    target_id = models.PositiveBigIntegerField()
    target = GenericForeignKey("target_type", "target_id")
    target_label = models.CharField(max_length=200)
    target_url = models.CharField(max_length=300, blank=True)
    reason = models.CharField(_("reason"), max_length=12, choices=Reason.choices)
    details = models.TextField(_("details"), blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    action = models.CharField(max_length=40, blank=True)
    note = models.CharField(_("note to the reporter"), max_length=255, blank=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    handled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [("moderate_content", "Can act on reported content and reviews")]


class AuditLog(models.Model):
    """Who changed what, and when. Never edited or deleted (SRS SEC-08)."""

    at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor_label = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=20, db_index=True)
    model = models.CharField(max_length=60, blank=True, db_index=True)
    object_id = models.CharField(max_length=40, blank=True)
    object_repr = models.CharField(max_length=200, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    path = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-at"]
        permissions = [("view_audit", "Can read the audit log")]


def _code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(8))


class GatePass(TimeStampedModel):
    """Entry pass for a guest, worker or delivery, checked at the gate (SRS GATE-01..GATE-06)."""

    class Kind(models.TextChoices):
        VISITOR = "visitor", _("Guest or visitor")
        WORKER = "worker", _("Worker or contractor")
        DELIVERY = "delivery", _("Delivery")
        STAY = "stay", _("Short-stay guest")
        SERVICE = "service", _("Service technician")

    code = models.CharField(max_length=10, unique=True, default=_code, editable=False)
    token = models.CharField(max_length=64, unique=True, default=secrets.token_urlsafe, editable=False)
    kind = models.CharField(_("type"), max_length=10, choices=Kind.choices, default=Kind.VISITOR)
    host = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="gate_passes", verbose_name=_("invited by"))
    guest_name = models.CharField(_("name of the person"), max_length=120)
    guest_mobile = models.CharField(_("their mobile"), max_length=20, blank=True)
    persons = models.PositiveSmallIntegerField(_("number of people"), default=1)
    vehicle_no = models.CharField(_("vehicle number"), max_length=30, blank=True)
    purpose = models.CharField(_("purpose"), max_length=150, blank=True)
    destination = models.CharField(_("going to (sector, road, house)"), max_length=150)
    valid_from = models.DateTimeField(_("valid from"))
    valid_until = models.DateTimeField(_("valid until"))
    multi_entry = models.BooleanField(_("may enter more than once"), default=False)
    cancelled = models.BooleanField(default=False)
    source_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.SET_NULL)
    source_id = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-valid_from"]
        permissions = [("check_gate_pass", "Can check passes at the gate")]

    def __str__(self):
        return f"{self.code} · {self.guest_name}"

    def get_absolute_url(self):
        return reverse("operations:pass_public", args=[self.token])

    @builtins.property
    def entries(self):
        return self.logs.filter(direction="in", allowed=True).count()

    @builtins.property
    def inside(self):
        last = self.logs.filter(allowed=True).order_by("-at").first()
        return bool(last and last.direction == "in")

    def verify(self, now=None):
        """Return (ok, reason)."""
        now = now or timezone.now()
        if self.cancelled:
            return False, _("Cancelled by the resident")
        if now < self.valid_from - timedelta(minutes=30):
            return False, _("Not valid yet")
        if now > self.valid_until:
            return False, _("Expired")
        if self.host.status not in (Profile.Status.ACTIVE, Profile.Status.GRACE):
            return False, _("The resident's account is not active")
        if not self.multi_entry and self.entries and not self.inside:
            return False, _("Already used")
        return True, _("Valid")

    @builtins.property
    def state(self):
        ok, reason = self.verify()
        return ("ok" if ok else "bad"), reason


class GateLog(models.Model):
    gate_pass = models.ForeignKey(GatePass, null=True, blank=True, on_delete=models.SET_NULL, related_name="logs")
    code_entered = models.CharField(max_length=20, blank=True)
    direction = models.CharField(max_length=3, choices=[("in", _("In")), ("out", _("Out"))])
    allowed = models.BooleanField(default=True)
    reason = models.CharField(max_length=120, blank=True)
    gate = models.CharField(max_length=40, blank=True)
    guard = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-at"]


class Page(models.Model):
    """Editable public page: about, how it works, terms, privacy and more."""

    slug = models.SlugField(unique=True)
    title = models.CharField(_("title"), max_length=150)
    summary = models.CharField(_("short summary"), max_length=255, blank=True)
    body = models.TextField(_("text"), help_text=_("Plain text. A line starting with ## is a heading, - starts a list item, "
                                                   "**words** are bold. Leave an empty line between paragraphs."))
    title_bn = models.CharField(_("title in Bangla"), max_length=150, blank=True)
    summary_bn = models.CharField(_("short summary in Bangla"), max_length=255, blank=True)
    body_bn = models.TextField(_("text in Bangla"), blank=True, help_text=_("Shown when the reader chooses Bangla. "
                                                                             "Leave empty to show the English text."))
    is_published = models.BooleanField(_("published"), default=True)
    in_footer = models.BooleanField(_("link in the footer"), default=False)
    order = models.PositiveSmallIntegerField(default=0)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "title"]
        permissions = [("edit_content", "Can edit pages, help and notices")]

    def _bn(self):
        from django.utils.translation import get_language
        return (get_language() or "").startswith("bn")

    @property
    def l_title(self):
        return self.title_bn if self._bn() and self.title_bn else self.title

    @property
    def l_summary(self):
        return self.summary_bn if self._bn() and self.body_bn and self.summary_bn else self.summary

    @property
    def l_body(self):
        return self.body_bn if self._bn() and self.body_bn else self.body

    def __str__(self):
        return self.title


class FAQ(models.Model):
    AUDIENCE = [("all", _("Everyone")), ("owner", _("Owners")), ("visitor", _("Visitors")),
                ("developer", _("Developers")), ("service", _("Service providers"))]
    question = models.CharField(_("question"), max_length=255)
    answer = models.TextField(_("answer"))
    audience = models.CharField(_("for"), max_length=10, choices=AUDIENCE, default="all")
    order = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(_("published"), default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "FAQ"
        verbose_name_plural = "FAQ"

    def __str__(self):
        return self.question
