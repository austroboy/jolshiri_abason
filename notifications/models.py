from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile


class Notification(models.Model):
    """In-app copy of every message sent through core.notify (SRS NOT-01..NOT-05)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    profile = models.ForeignKey(Profile, null=True, blank=True, on_delete=models.CASCADE, related_name="notifications")
    subject = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    url = models.CharField(max_length=300, blank=True)
    is_broadcast = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at"])]

    def __str__(self):
        return self.subject


class NotificationSetting(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_setting")
    email = models.BooleanField(_("also send by e-mail"), default=True)
    announcements = models.BooleanField(_("announcements from the Authority"), default=True)

    @classmethod
    def for_user(cls, user):
        return cls.objects.get_or_create(user=user)[0]
