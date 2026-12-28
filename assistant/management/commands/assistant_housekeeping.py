"""Drop expired saved answers and guest chats older than 90 days (members keep theirs for a year)."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from assistant.models import CachedAnswer, Conversation


class Command(BaseCommand):
    def handle(self, *args, **opts):
        now = timezone.now()
        a = CachedAnswer.objects.filter(expires_at__lt=now).delete()[0]
        g = Conversation.objects.filter(user=None, updated_at__lt=now - timedelta(days=90)).delete()[0]
        m = Conversation.objects.filter(user__isnull=False, updated_at__lt=now - timedelta(days=365)).delete()[0]
        self.stdout.write(f"Jolshiri One: removed {a} saved answers, {g + m} old chats")
