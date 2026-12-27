"""Run daily: ask owners to confirm live listings every 30 days, pause after 37 (SRS LST-15)."""
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from listings.models import Property


class Command(BaseCommand):
    def handle(self, *args, **opts):
        now = timezone.now()
        asked = paused = 0
        for p in Property.objects.filter(status=Property.Status.PUBLISHED).select_related("owner__user"):
            if not p.last_confirmed_at:
                continue
            age = (now - p.last_confirmed_at).days
            if age >= 37:
                p.status = Property.Status.PAUSED
                p.review_note = "Paused: availability not confirmed"
                p.save(update_fields=["status", "review_note"])
                paused += 1
            elif age == 30:
                send_mail("Is your property still available?",
                          f'Please confirm that "{p.title}" is still available, from My properties. '
                          "It will be paused in 7 days without a reply.",
                          settings.DEFAULT_FROM_EMAIL, [p.owner.user.email], fail_silently=True)
                asked += 1
        self.stdout.write(self.style.SUCCESS(f"Asked: {asked}; paused: {paused}"))
