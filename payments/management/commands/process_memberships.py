"""Run daily (cron): expire memberships, send renewal reminders, re-check open payments.

    python manage.py process_memberships
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import Profile
from payments import services
from payments.models import Payment, Refund


class Command(BaseCommand):
    help = "Expire memberships, send reminders and re-check unconfirmed payments."

    def handle(self, *args, **opts):
        changed = 0
        for p in Profile.objects.filter(status__in=[Profile.Status.ACTIVE, Profile.Status.GRACE]):
            before = p.status
            services.refresh_profile_status(p)
            changed += before != p.status
        reminders = services.send_renewal_reminders()
        # SRS PAY-07: ask the gateway about payments left open for 15 minutes.
        cutoff = timezone.now() - timedelta(minutes=15)
        open_payments = Payment.objects.filter(status=Payment.Status.PENDING, created_at__lt=cutoff,
                                               created_at__gt=timezone.now() - timedelta(days=3))
        checked = 0
        for pay in open_payments:
            services.confirm(pay)
            checked += 1
        for r in Refund.objects.filter(status=Refund.Status.SENT):
            services.check_refund(r)
        self.stdout.write(self.style.SUCCESS(
            f"Status changes: {changed}; reminders: {reminders}; payments re-checked: {checked}"))
