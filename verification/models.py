import os
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile
from core.models import TimeStampedModel
from core.storage import private_storage
from core.validators import doc_extension, doc_size


def doc_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"verification/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}"


class DocumentType(models.Model):
    """Papers asked for each account type (SRS 5.3)."""

    name = models.CharField(_("name"), max_length=100)
    kinds = models.CharField(_("account types"), max_length=80, help_text=_("Comma separated, e.g. owner,developer"))
    required = models.BooleanField(_("required"), default=True)
    has_expiry = models.BooleanField(_("has expiry date"), default=False)
    help_text = models.CharField(_("help"), max_length=200, blank=True)
    provider_types = models.CharField(_("only for these service provider types"), max_length=40, blank=True,
                                      help_text=_("Comma separated: shop, company, individual. Empty means all."))
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    @classmethod
    def for_kind(cls, kind):
        return [d for d in cls.objects.all() if kind in [k.strip() for k in d.kinds.split(",")]]

    @classmethod
    def for_profile(cls, profile):
        """A tutor has no trade licence or shop photo; a shop does not need a teaching certificate."""
        docs = cls.for_kind(profile.kind)
        if profile.kind != "service":
            return docs
        info = getattr(profile, "provider_info", None)
        ptype = info.provider_type if info else "shop"
        return [d for d in docs if not d.provider_types or ptype in [t.strip() for t in d.provider_types.split(",")]]


class VerificationRequest(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Not submitted")
        SUBMITTED = "submitted", _("Waiting for review")
        NEEDS_MORE = "needs_more", _("More documents needed")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="verifications")
    status = models.CharField(_("status"), max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="assigned_verifications")
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    officer_note = models.TextField(_("message to applicant"), blank=True)
    internal_note = models.TextField(_("internal note"), blank=True)
    applicant_note = models.TextField(_("note from applicant"), blank=True)

    class Meta:
        ordering = ["submitted_at"]
        permissions = [("decide_verification", "Can approve or reject verification"),
                       ("view_identity_documents", "Can view identity documents")]

    def __str__(self):
        return f"{self.profile} · {self.get_status_display()}"

    @property
    def age_hours(self):
        if not self.submitted_at:
            return 0
        return int((timezone.now() - self.submitted_at).total_seconds() // 3600)

    @property
    def tone(self):
        return {"approved": "ok", "submitted": "info", "needs_more": "warn", "rejected": "bad"}.get(self.status, "muted")


class VerificationDocument(TimeStampedModel):
    request = models.ForeignKey(VerificationRequest, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.ForeignKey(DocumentType, on_delete=models.PROTECT, verbose_name=_("document"))
    file = models.FileField(_("file"), storage=private_storage, upload_to=doc_path,
                            validators=[doc_extension, doc_size])
    number = models.CharField(_("document number"), max_length=60, blank=True)
    expires_on = models.DateField(_("expires on"), null=True, blank=True)
    original_name = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["doc_type__order", "-created_at"]

    def __str__(self):
        return f"{self.doc_type} for {self.request.profile}"

    @property
    def is_expired(self):
        return bool(self.expires_on and self.expires_on < timezone.localdate())

    @property
    def is_image(self):
        return self.file.name.lower().rsplit(".", 1)[-1] in ("jpg", "jpeg", "png", "webp")


class DocumentAccessLog(models.Model):
    """Every view of a private document is recorded (SRS VER-07)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    file_name = models.CharField(max_length=255)
    object_label = models.CharField(max_length=255)
    reason = models.CharField(max_length=60, default="view")
    ip = models.GenericIPAddressField(null=True, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-at"]
