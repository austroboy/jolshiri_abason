import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import TimeStampedModel

from .validators import normalize_mobile


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, mobile, password, **extra):
        if not email:
            raise ValueError("Email is required")
        if not mobile:
            raise ValueError("Mobile number is required")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, mobile=normalize_mobile(mobile), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, mobile, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, mobile, password, **extra)

    def create_superuser(self, email, mobile, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, email_verified=True, mobile_verified=True)
        return self._create_user(email, mobile, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """One identity: one email, one mobile, one password.

    A person can hold up to one profile of each kind under this identity
    (SRS ACC-01).
    """

    email = models.EmailField(_("email"), unique=True)
    mobile = models.CharField(_("mobile number"), max_length=20, unique=True)
    full_name = models.CharField(_("full name"), max_length=150)
    nid_number = models.CharField(_("NID number"), max_length=20, unique=True, null=True, blank=True)
    email_verified = models.BooleanField(_("email verified"), default=False)
    mobile_verified = models.BooleanField(_("mobile verified"), default=False)
    preferred_language = models.CharField(_("language"), max_length=5, default="en",
                                          choices=settings.LANGUAGES)
    is_active = models.BooleanField(_("active"), default=True)
    is_staff = models.BooleanField(_("staff"), default=False)
    date_joined = models.DateTimeField(_("joined"), default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["mobile", "full_name"]

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    @property
    def is_verified(self):
        return self.email_verified and self.mobile_verified

    @property
    def initials(self):
        parts = [p for p in self.full_name.split() if p]
        return "".join(p[0] for p in parts[:2]).upper() or self.email[:1].upper()

    def get_short_name(self):
        return self.full_name.split()[0] if self.full_name else self.email


class Profile(TimeStampedModel):
    """An account of one kind (owner, visitor, developer, service provider)."""

    class Kind(models.TextChoices):
        OWNER = "owner", _("Owner")
        VISITOR = "visitor", _("Visitor")
        DEVELOPER = "developer", _("Developer")
        SERVICE = "service", _("Service provider")

    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        PAYMENT_PENDING = "payment_pending", _("Payment pending")
        UNDER_REVIEW = "under_review", _("Under review")
        ACTIVE = "active", _("Active")
        GRACE = "grace", _("Grace period")
        EXPIRED = "expired", _("Expired")
        SUSPENDED = "suspended", _("Suspended")
        CLOSED = "closed", _("Closed")

    KIND_HELP = {
        "owner": _("Post plots, buildings and flats, invite developer and interior bids, host stays and request services."),
        "visitor": _("See full listings, save and compare, message owners, book stays and request site visits."),
        "developer": _("Bid on plots for construction or joint venture and on interior work, and show your portfolio."),
        "service": _("Offer electrical, sanitary and other household services and receive requests from owners."),
    }

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profiles")
    kind = models.CharField(_("account type"), max_length=20, choices=Kind.choices)
    status = models.CharField(_("status"), max_length=20, choices=Status.choices, default=Status.PAYMENT_PENDING,
                              db_index=True)
    display_name = models.CharField(_("display name"), max_length=150)
    bio = models.TextField(_("about"), blank=True)
    avatar = models.ImageField(_("photo or logo"), upload_to="avatars/%Y/%m/", blank=True)
    sector = models.CharField(_("sector or area"), max_length=60, blank=True)
    company_name = models.CharField(_("company or shop name"), max_length=200, blank=True)
    trade_licence_no = models.CharField(_("trade licence number"), max_length=60, blank=True)
    tin = models.CharField(_("TIN"), max_length=20, blank=True)
    bin_number = models.CharField(_("BIN"), max_length=20, blank=True)
    website = models.URLField(_("website"), blank=True)
    valid_from = models.DateTimeField(_("valid from"), null=True, blank=True)
    valid_until = models.DateTimeField(_("valid until"), null=True, blank=True, db_index=True)
    is_verified = models.BooleanField(_("verified"), default=False)
    status_note = models.CharField(_("status note"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("profile")
        verbose_name_plural = _("profiles")
        constraints = [
            models.UniqueConstraint(fields=["user", "kind"], name="one_profile_per_kind"),
        ]
        ordering = ["kind"]

    def __str__(self):
        return f"{self.display_name} ({self.get_kind_display()})"

    @property
    def is_paid_active(self):
        """Paid, approved and inside its validity period."""
        if self.status != self.Status.ACTIVE:
            return False
        return self.valid_until is None or self.valid_until >= timezone.now()

    @property
    def can_message(self):
        return self.is_paid_active  # SRS MSG-01

    @property
    def days_left(self):
        if not self.valid_until:
            return None
        return max(0, (self.valid_until - timezone.now()).days)

    @property
    def help_text(self):
        return self.KIND_HELP.get(self.kind, "")

    @property
    def is_business(self):
        return self.kind in (self.Kind.DEVELOPER, self.Kind.SERVICE)

    @property
    def status_tone(self):
        return {
            "active": "ok", "under_review": "info", "payment_pending": "warn", "grace": "warn",
            "expired": "bad", "suspended": "bad", "closed": "muted", "draft": "muted",
        }.get(self.status, "muted")

    def get_absolute_url(self):
        return reverse("accounts:profile_public", args=[self.pk])


class OTPCode(models.Model):
    """One-time code for email or mobile verification and password reset."""

    class Purpose(models.TextChoices):
        EMAIL = "email", _("Verify email")
        MOBILE = "mobile", _("Verify mobile")
        RESET = "reset", _("Password reset")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="otp_codes")
    purpose = models.CharField(max_length=10, choices=Purpose.choices)
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["user", "purpose", "used_at"])]

    @staticmethod
    def _hash(code):
        return hashlib.sha256(f"{settings.SECRET_KEY}:{code}".encode()).hexdigest()

    @classmethod
    def issue(cls, user, purpose):
        """Invalidate earlier codes and create a new six-digit code. Returns the plain code."""
        now = timezone.now()
        cls.objects.filter(user=user, purpose=purpose, used_at__isnull=True).update(used_at=now)
        code = f"{secrets.randbelow(1_000_000):06d}"
        cls.objects.create(
            user=user, purpose=purpose, code_hash=cls._hash(code),
            expires_at=now + timedelta(minutes=settings.OTP_TTL_MINUTES),
        )
        return code

    @classmethod
    def verify_code(cls, user, purpose, code):
        """Return True and mark used if the code is right; count failed attempts."""
        otp = cls.objects.filter(user=user, purpose=purpose, used_at__isnull=True).order_by("-created_at").first()
        if not otp or otp.expires_at < timezone.now() or otp.attempts >= settings.OTP_MAX_ATTEMPTS:
            return False
        if secrets.compare_digest(otp.code_hash, cls._hash((code or "").strip())):
            otp.used_at = timezone.now()
            otp.save(update_fields=["used_at"])
            return True
        otp.attempts += 1
        otp.save(update_fields=["attempts"])
        return False
