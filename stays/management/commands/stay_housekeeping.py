"""Run every 15 minutes or hourly: expire holds and unanswered requests, release host shares,
return deposits, publish reviews."""
from django.core.management.base import BaseCommand

from stays import services


class Command(BaseCommand):
    def handle(self, *args, **opts):
        e = services.expire_stale()
        r = services.release_due()
        d = services.return_deposits()
        services.publish_reviews()
        self.stdout.write(self.style.SUCCESS(f"Expired: {e}; released: {r}; deposits returned: {d}"))
