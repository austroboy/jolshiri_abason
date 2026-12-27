from django.core.management.base import BaseCommand
from django.utils import timezone

from core.notify import notify
from operations import logic
from operations.models import Ticket


class Command(BaseCommand):
    help = "Close resolved cases after 7 quiet days and remind staff about overdue ones. Run hourly."

    def handle(self, *args, **opts):
        closed = logic.close_stale()
        n = 0
        for t in Ticket.objects.filter(status__in=Ticket.ACTIVE, due_at__lt=timezone.now()).select_related("assigned_to"):
            people = [t.assigned_to] if t.assigned_to else list(logic.staff_with("operations.handle_ticket")[:3])
            for u in people:
                from notifications.models import Notification
                if not Notification.objects.filter(user=u, subject=f"Overdue: {t.number}",
                                                   created_at__date=timezone.localdate()).exists():
                    notify(u, f"Overdue: {t.number}", f"\"{t.subject}\" was due {timezone.localtime(t.due_at):%d %b, %I:%M %p}.",
                           t.get_absolute_url())
                    n += 1
        self.stdout.write(f"Closed: {closed}; overdue reminders: {n}")
