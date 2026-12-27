import uuid
from decimal import Decimal

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile
from core.models import TimeStampedModel

MONEY = {"max_digits": 12, "decimal_places": 2}


class Plan(TimeStampedModel):
    """A registration plan for one account type. Every amount is set by the admin (SRS MEM-01..05)."""

    kind = models.CharField(_("account type"), max_length=20, choices=Profile.Kind.choices, db_index=True)
    name = models.CharField(_("plan name"), max_length=80)
    description = models.CharField(_("short description"), max_length=255, blank=True)
    registration_fee = models.DecimalField(_("registration fee (BDT)"), validators=[MinValueValidator(0)], **MONEY)
    renewal_fee = models.DecimalField(_("renewal fee (BDT)"), validators=[MinValueValidator(0)], **MONEY)
    validity_days = models.PositiveIntegerField(_("validity (days)"), default=365)
    grace_days = models.PositiveIntegerField(_("grace period (days)"), default=7)
    reminder_days = models.CharField(_("reminder days before expiry"), max_length=50, default="30,15,7,1,0",
                                     help_text=_("Comma separated, for example 30,15,7,1,0"))
    requires_review = models.BooleanField(_("documents checked before opening"), default=True,
                                          help_text=_("If off, the account opens as soon as payment is validated."))
    refund_on_rejection = models.CharField(
        _("refund if rejected"), max_length=20, default="less_charge",
        choices=[("full", _("Full refund")), ("less_charge", _("Refund less gateway charge")), ("none", _("No refund"))])
    is_active = models.BooleanField(_("offered"), default=True)
    is_default = models.BooleanField(_("default plan for this type"), default=False)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["kind", "sort_order", "registration_fee"]
        verbose_name = _("plan")
        verbose_name_plural = _("plans and fees")

    def __str__(self):
        return f"{self.get_kind_display()} · {self.name}"

    @property
    def reminder_list(self):
        out = []
        for part in self.reminder_days.split(","):
            part = part.strip()
            if part.isdigit():
                out.append(int(part))
        return sorted(set(out), reverse=True)

    def save(self, *args, **kwargs):
        old = Plan.objects.filter(pk=self.pk).first() if self.pk else None
        super().save(*args, **kwargs)
        changed_by = getattr(self, "_changed_by", None)
        if old:
            for field in ("registration_fee", "renewal_fee", "validity_days", "grace_days"):
                a, b = getattr(old, field), getattr(self, field)
                if a != b:
                    fmt = (lambda v: f"{Decimal(v):.2f}") if "fee" in field else str
                    PlanChange.objects.create(plan=self, field=field, old_value=fmt(a), new_value=fmt(b),
                                              changed_by=changed_by)
        else:
            PlanChange.objects.create(plan=self, field="created", old_value="",
                                      new_value=f"{self.registration_fee}/{self.renewal_fee}/{self.validity_days}d",
                                      changed_by=changed_by)
        if self.is_default:
            Plan.objects.filter(kind=self.kind, is_default=True).exclude(pk=self.pk).update(is_default=False)


class PlanChange(models.Model):
    """History of every price or validity change (SRS MEM-06)."""

    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="changes")
    field = models.CharField(max_length=40)
    old_value = models.CharField(max_length=60)
    new_value = models.CharField(max_length=60)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at"]


class Coupon(TimeStampedModel):
    """Waivers and special rates for approved groups (SRS MEM-11)."""

    code = models.CharField(_("code"), max_length=30, unique=True)
    discount_type = models.CharField(_("type"), max_length=10, choices=[("percent", _("Percent")), ("fixed", _("Fixed BDT"))])
    value = models.DecimalField(_("value"), **MONEY)
    kinds = models.CharField(_("account types"), max_length=80, blank=True,
                             help_text=_("Comma separated (owner,visitor,developer,service). Empty means all."))
    applies_to = models.CharField(_("applies to"), max_length=20, default="both",
                                  choices=[("registration", _("Registration")), ("renewal", _("Renewal")), ("both", _("Both"))])
    max_uses = models.PositiveIntegerField(_("maximum uses"), default=0, help_text=_("0 means no limit"))
    used_count = models.PositiveIntegerField(_("used"), default=0, editable=False)
    valid_until = models.DateTimeField(_("valid until"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    reason = models.CharField(_("reason"), max_length=200)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")

    def __str__(self):
        return self.code

    def is_usable(self, kind, purpose):
        if not self.is_active:
            return False
        if self.valid_until and self.valid_until < timezone.now():
            return False
        if self.max_uses and self.used_count >= self.max_uses:
            return False
        allowed = [k.strip() for k in self.kinds.split(",") if k.strip()]
        if allowed and kind not in allowed:
            return False
        return self.applies_to in ("both", purpose)

    def discount_for(self, amount):
        amount = Decimal(amount)
        if self.discount_type == "percent":
            d = (amount * self.value / Decimal(100)).quantize(Decimal("0.01"))
        else:
            d = self.value
        return min(amount, max(Decimal(0), d))


class GatewaySetting(TimeStampedModel):
    """SSLCommerz connection. Credentials are entered by the finance admin."""

    class Mode(models.TextChoices):
        MOCK = "mock", _("Demo (no real payment)")
        SANDBOX = "sandbox", _("SSLCommerz sandbox")
        LIVE = "live", _("SSLCommerz live")

    mode = models.CharField(_("mode"), max_length=10, choices=Mode.choices, default=Mode.MOCK)
    store_id = models.CharField(_("store ID"), max_length=100, blank=True)
    store_password = models.CharField(_("store password"), max_length=200, blank=True)
    public_base_url = models.URLField(_("public site address"), blank=True,
                                      help_text=_("Used for the IPN address, for example https://jolshiri.example.bd. "
                                                  "Leave empty to use the address of the current request."))
    min_amount = models.DecimalField(_("minimum per transaction"), default=Decimal("10"), **MONEY)
    max_amount = models.DecimalField(_("maximum per transaction"), default=Decimal("500000"), **MONEY)

    class Meta:
        verbose_name = _("payment gateway setting")
        verbose_name_plural = _("payment gateway setting")

    def __str__(self):
        return f"SSLCommerz ({self.get_mode_display()})"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _c = cls.objects.get_or_create(pk=1)
        # Allow the server to supply credentials through the environment.
        import os
        if not obj.store_id and os.environ.get("SSLCZ_STORE_ID"):
            obj.store_id = os.environ["SSLCZ_STORE_ID"]
            obj.store_password = os.environ.get("SSLCZ_STORE_PASSWORD", "")
            obj.mode = os.environ.get("SSLCZ_MODE", "sandbox")
            obj.save()
        return obj


def new_tran_id():
    return "JA" + timezone.now().strftime("%y%m%d") + uuid.uuid4().hex[:12].upper()


class Payment(TimeStampedModel):
    """One attempt to pay. Accepted only after server-side validation (SRS PAY-03..05)."""

    class Purpose(models.TextChoices):
        REGISTRATION = "registration", _("Registration fee")
        RENEWAL = "renewal", _("Renewal fee")
        SERVICE_FEE = "service_fee", _("Service request fee")
        BOOKING = "booking", _("Stay booking")
        FEATURED = "featured", _("Featured listing")
        OTHER = "other", _("Other")

    class Status(models.TextChoices):
        INITIATED = "initiated", _("Started")
        PENDING = "pending", _("Waiting for confirmation")
        PAID = "paid", _("Paid")
        RISK_HOLD = "risk_hold", _("Held for review")
        FAILED = "failed", _("Failed")
        CANCELLED = "cancelled", _("Cancelled")
        REFUNDED = "refunded", _("Refunded")
        PART_REFUNDED = "part_refunded", _("Partly refunded")

    tran_id = models.CharField(_("transaction ID"), max_length=30, unique=True, default=new_tran_id, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payments")
    profile = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="payments")
    purpose = models.CharField(_("purpose"), max_length=20, choices=Purpose.choices)
    description = models.CharField(_("description"), max_length=200)
    plan = models.ForeignKey(Plan, null=True, blank=True, on_delete=models.PROTECT, related_name="payments")
    coupon = models.ForeignKey(Coupon, null=True, blank=True, on_delete=models.SET_NULL)
    list_amount = models.DecimalField(_("price before discount"), **MONEY)
    discount = models.DecimalField(_("discount"), default=Decimal("0"), **MONEY)
    amount = models.DecimalField(_("amount"), **MONEY)
    currency = models.CharField(max_length=3, default="BDT")
    status = models.CharField(_("status"), max_length=20, choices=Status.choices, default=Status.INITIATED, db_index=True)
    gateway_mode = models.CharField(max_length=10, default="mock")
    session_key = models.CharField(max_length=100, blank=True)
    val_id = models.CharField(_("validation ID"), max_length=80, unique=True, null=True, blank=True)
    bank_tran_id = models.CharField(_("bank transaction ID"), max_length=80, blank=True)
    method = models.CharField(_("payment method"), max_length=60, blank=True)
    card_brand = models.CharField(max_length=40, blank=True)
    store_amount = models.DecimalField(_("amount after gateway charge"), null=True, blank=True, **MONEY)
    risk_level = models.CharField(max_length=5, blank=True)
    risk_title = models.CharField(max_length=100, blank=True)
    gateway_data = models.JSONField(default=dict, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    paid_at = models.DateTimeField(_("paid at"), null=True, blank=True)
    ipn_count = models.PositiveIntegerField(default=0)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    receipt_no = models.CharField(_("receipt number"), max_length=30, unique=True, null=True, blank=True)
    applied = models.BooleanField(_("effect applied"), default=False,
                                  help_text=_("True once the account, booking or request has been updated."))
    # What the payment is for, in later modules (booking, service request, ...).
    target_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.SET_NULL)
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    target = GenericForeignKey("target_type", "target_id")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("payment")
        verbose_name_plural = _("payments")

    def __str__(self):
        return f"{self.tran_id} · {self.amount} BDT · {self.get_status_display()}"

    @property
    def gateway_charge(self):
        if self.store_amount is None:
            return None
        return (self.amount - self.store_amount).quantize(Decimal("0.01"))

    @property
    def status_tone(self):
        return {"paid": "ok", "pending": "info", "initiated": "muted", "risk_hold": "warn", "failed": "bad",
                "cancelled": "muted", "refunded": "info", "part_refunded": "info"}.get(self.status, "muted")

    @property
    def is_final(self):
        return self.status in (self.Status.PAID, self.Status.REFUNDED, self.Status.PART_REFUNDED)

    def assign_receipt_no(self):
        if not self.receipt_no:
            self.receipt_no = f"JA-{timezone.localdate():%Y}-{self.pk:07d}"


class Membership(TimeStampedModel):
    """A paid period of validity for a profile (SRS MEM-02, MEM-08)."""

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="memberships")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    payment = models.OneToOneField(Payment, on_delete=models.PROTECT, related_name="membership")
    is_renewal = models.BooleanField(default=False)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()

    class Meta:
        ordering = ["-ends_at"]

    def __str__(self):
        return f"{self.profile} {self.starts_at:%d %b %Y} – {self.ends_at:%d %b %Y}"


class Refund(TimeStampedModel):
    """Refund to the original payment method (SRS PAY-10)."""

    class Status(models.TextChoices):
        REQUESTED = "requested", _("Requested")
        APPROVED = "approved", _("Approved")
        SENT = "sent", _("Sent to gateway")
        COMPLETED = "completed", _("Completed")
        FAILED = "failed", _("Failed")
        REJECTED = "rejected", _("Rejected")

    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(_("amount"), **MONEY)
    reason = models.CharField(_("reason"), max_length=255)
    status = models.CharField(_("status"), max_length=20, choices=Status.choices, default=Status.REQUESTED)
    reference = models.CharField(_("our reference"), max_length=40, unique=True, default=new_tran_id, editable=False)
    gateway_ref_id = models.CharField(_("gateway refund ID"), max_length=80, blank=True)
    gateway_data = models.JSONField(default=dict, blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Refund {self.amount} on {self.payment.tran_id}"


class ReminderLog(models.Model):
    """Stops the same renewal reminder being sent twice."""

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE)
    valid_until = models.DateTimeField()
    days_before = models.IntegerField()
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["profile", "valid_until", "days_before"], name="one_reminder")]
