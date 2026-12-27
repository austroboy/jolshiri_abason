"""Run hourly: refund fees of unanswered requests and schedule maintenance visits."""
from django.core.management.base import BaseCommand

from services import logic


class Command(BaseCommand):
    def handle(self, *args, **opts):
        e = logic.expire_unanswered()
        v = logic.schedule_contract_visits()
        self.stdout.write(self.style.SUCCESS(f"Expired and refunded: {e}; maintenance visits scheduled: {v}"))
