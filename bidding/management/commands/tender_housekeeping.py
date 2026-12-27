"""Run hourly or daily: close tenders whose time has passed, warn about closing and late milestones."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.urls import reverse
from django.utils import timezone

from bidding.models import Milestone, Tender
from core.notify import notify


class Command(BaseCommand):
    def handle(self, *args, **opts):
        now = timezone.now()
        closed = 0
        for t in Tender.objects.filter(status__in=[Tender.Status.OPEN, Tender.Status.BAFO]):
            before = t.status
            t.refresh_state()
            if t.status != before:
                closed += 1
                notify(t.owner, "Your tender has closed", f'"{t.title}" closed with {t.live_bids().count()} bid(s). '
                       "You can now compare them.", reverse("bidding:tender", args=[t.pk]))
        soon = Tender.objects.filter(status=Tender.Status.OPEN, closes_at__gt=now + timedelta(hours=23),
                                     closes_at__lte=now + timedelta(hours=24))
        for t in soon:
            for b in t.live_bids():
                notify(b.developer, "Tender closes in 24 hours", f'"{t.title}" closes tomorrow.')
        late = 0
        for m in Milestone.objects.filter(due_date=timezone.localdate() - timedelta(days=1)).exclude(status="accepted")\
                .select_related("project"):
            for party in (m.project.owner, m.project.developer):
                notify(party, "Milestone overdue", f'"{m.title}" on "{m.project.title}" is past its date.',
                       reverse("bidding:project", args=[m.project_id]))
            late += 1
        self.stdout.write(self.style.SUCCESS(f"Closed: {closed}; closing soon: {soon.count()}; late milestones: {late}"))
