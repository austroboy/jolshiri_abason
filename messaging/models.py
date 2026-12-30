import builtins
import os
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile
from core.storage import private_storage

from .crypto import decrypt, encrypt


def attachment_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()[:8]
    return f"messages/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}"


class Conversation(models.Model):
    """A private chat between two profiles, optionally about one item (SRS MSG-07)."""

    CONTEXT_TYPES = [("", _("General")), ("property", _("Property")), ("tender", _("Tender")), ("project", _("Project")),
                     ("booking", _("Stay booking")), ("stay", _("Stay")), ("service", _("Service request")),
                     ("wanted", _("Buyer request")), ("staffoffer", _("Staff available")),
                     ("staffneed", _("Staff needed"))]

    context_type = models.CharField(max_length=12, choices=CONTEXT_TYPES, blank=True, default="")
    context_id = models.PositiveBigIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-last_message_at"]

    def __str__(self):
        return f"Conversation {self.pk}"

    def other(self, profile):
        for m in self.members.all():
            if m.profile_id != profile.pk:
                return m.profile
        return None

    def member(self, profile):
        for m in self.members.all():
            if m.profile_id == profile.pk:
                return m
        return None

    @builtins.property
    def context(self):
        """The item this chat is about, as (label, title, url) or None."""
        if not self.context_type or not self.context_id:
            return None
        from django.urls import NoReverseMatch, reverse
        try:
            if self.context_type == "property":
                from listings.models import Property
                obj = Property.objects.filter(pk=self.context_id).first()
                return obj and (_("Property"), f"{obj.title} · {obj.sector}", obj.get_absolute_url())
            if self.context_type == "wanted":
                from listings.models import WantedPost
                obj = WantedPost.objects.filter(pk=self.context_id).first()
                return obj and (_("Buyer request"), obj.title, obj.get_absolute_url())
            if self.context_type in ("staffoffer", "staffneed"):
                from services.models import StaffNeed, StaffOffer
                model = StaffOffer if self.context_type == "staffoffer" else StaffNeed
                obj = model.objects.filter(pk=self.context_id).first()
                return obj and (dict(self.CONTEXT_TYPES)[self.context_type], str(obj), obj.get_absolute_url())
            if self.context_type == "tender":
                from bidding.models import Tender
                obj = Tender.objects.filter(pk=self.context_id).first()
                return obj and (_("Tender"), obj.title, obj.get_absolute_url())
            if self.context_type == "project":
                from bidding.models import Project
                obj = Project.objects.filter(pk=self.context_id).first()
                return obj and (_("Project"), obj.title, obj.get_absolute_url())
            from django.apps import apps
            label = dict(self.CONTEXT_TYPES).get(self.context_type)
            if self.context_type in ("booking", "stay") and apps.is_installed("stays"):
                Model = apps.get_model("stays", "Booking" if self.context_type == "booking" else "StayListing")
                obj = Model.objects.filter(pk=self.context_id).first()
                return obj and (label, str(obj), obj.get_absolute_url())
            if self.context_type == "service" and apps.is_installed("services"):
                Model = apps.get_model("services", "ServiceRequest")
                obj = Model.objects.filter(pk=self.context_id).first()
                return obj and (label, str(obj), obj.get_absolute_url())
        except (NoReverseMatch, LookupError):
            return None
        return None


class Member(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="members")
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="chat_memberships")
    last_read_at = models.DateTimeField(null=True, blank=True)
    last_delivered_at = models.DateTimeField(null=True, blank=True)
    cleared_at = models.DateTimeField(null=True, blank=True)
    muted = models.BooleanField(default=False)
    archived = models.BooleanField(default=False)
    pinned = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["conversation", "profile"], name="one_membership")]


class Message(models.Model):
    class Kind(models.TextChoices):
        TEXT = "text", _("Text")
        IMAGE = "image", _("Photo")
        FILE = "file", _("File")
        VOICE = "voice", _("Voice note")
        SYSTEM = "system", _("Notice")

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="sent_messages", null=True)
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.TEXT)
    body_enc = models.TextField(blank=True)
    attachment = models.FileField(storage=private_storage, upload_to=attachment_path, blank=True)
    attachment_name = models.CharField(max_length=200, blank=True)
    attachment_size = models.PositiveIntegerField(default=0)
    reply_to = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    deleted_for_all = models.BooleanField(default=False)
    off_platform_warning = models.BooleanField(default=False)
    is_auto = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["created_at", "id"]

    @builtins.property
    def body(self):
        return "" if self.deleted_for_all else decrypt(self.body_enc)

    @body.setter
    def body(self, value):
        self.body_enc = encrypt(value)

    @builtins.property
    def preview(self):
        if self.deleted_for_all:
            return _("This message was deleted")
        if self.kind == self.Kind.IMAGE:
            return _("Photo")
        if self.kind == self.Kind.VOICE:
            return _("Voice note")
        if self.kind == self.Kind.FILE:
            return self.attachment_name or _("File")
        return self.body[:80]


class HiddenMessage(models.Model):
    """'Delete for me'."""

    message = models.ForeignKey(Message, on_delete=models.CASCADE)
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["message", "profile"], name="hide_once")]


class Block(models.Model):
    blocker = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="blocks_made")
    blocked = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="blocks_received")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["blocker", "blocked"], name="block_once")]


class ChatPreference(models.Model):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="chat_pref")
    hide_last_seen = models.BooleanField(_("hide my last seen"), default=False)
    away_enabled = models.BooleanField(_("send an automatic away reply"), default=False)
    away_message = models.CharField(_("away message"), max_length=255, blank=True,
                                    default="Thank you for your message. I will reply soon.")
    quick_replies = models.TextField(_("quick replies"), blank=True,
                                     default="Is it still available?\nCan I visit this week?\nPlease share more photos.\nThank you.",
                                     help_text=_("One per line"))
    last_seen_at = models.DateTimeField(null=True, blank=True)

    @builtins.property
    def quick_list(self):
        return [q.strip() for q in self.quick_replies.splitlines() if q.strip()][:8]


class Report(models.Model):
    """A member reports a conversation. Staff may read it only through this (SRS MSG-09, MSG-10)."""

    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        DISMISSED = "dismissed", _("No action")
        ACTIONED = "actioned", _("Action taken")

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="reports")
    reporter = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="+")
    reported = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="reports_against")
    message = models.ForeignKey(Message, null=True, blank=True, on_delete=models.SET_NULL)
    reason = models.CharField(_("reason"), max_length=30, choices=[
        ("spam", _("Spam or advertising")), ("fraud", _("Asking for money or fraud")), ("abuse", _("Abuse or threats")),
        ("fake", _("Fake listing or identity")), ("other", _("Other"))])
    details = models.TextField(_("details"), blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    staff_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [("review_message_reports", "Can review reported conversations")]
