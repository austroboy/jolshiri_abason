from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Conversation(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
                             related_name="assistant_conversations")
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    profile_kind = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = _("assistant conversation")

    def __str__(self):
        return f"#{self.pk} {self.user or 'guest'}"


class Message(models.Model):
    class Source(models.TextChoices):
        GEMINI = "gemini", _("Gemini")
        CACHE = "cache", _("Saved answer")
        LOCAL = "local", _("Platform guide")
        BUSY = "busy", _("Guide while busy")
        LIMIT = "limit", _("Limit reached")
        USER = "user", _("Member")

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=[("user", "user"), ("assistant", "assistant")])
    text = models.TextField()
    lang = models.CharField(max_length=10, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.USER, db_index=True)
    model = models.CharField(max_length=60, blank=True)
    latency_ms = models.PositiveIntegerField(default=0)
    feedback = models.SmallIntegerField(default=0, help_text=_("1 helpful, -1 not helpful"))
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at", "pk"]
        verbose_name = _("assistant message")


class CachedAnswer(models.Model):
    """Answers to general questions, shared by everyone who asks the same thing in the same language."""
    key = models.CharField(max_length=64, unique=True)
    question = models.CharField(max_length=300)
    lang = models.CharField(max_length=10)
    audience = models.CharField(max_length=20)
    answer = models.TextField()
    hits = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        verbose_name = _("saved answer")
