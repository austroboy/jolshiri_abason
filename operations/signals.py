"""Gate passes made automatically for confirmed stays and accepted service jobs."""
from datetime import datetime, time, timedelta

from django.contrib.contenttypes.models import ContentType
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from services.models import ServiceRequest
from stays.models import Booking


def _make(source, **kw):
    from .models import GatePass
    ct = ContentType.objects.get_for_model(source)
    if GatePass.objects.filter(source_type=ct, source_id=source.pk).exists():
        return None
    return GatePass.objects.create(source_type=ct, source_id=source.pk, **kw)


def _cancel(source):
    from .models import GatePass
    ct = ContentType.objects.get_for_model(source)
    GatePass.objects.filter(source_type=ct, source_id=source.pk, cancelled=False).update(cancelled=True)


def _aware(d, t):
    return timezone.make_aware(datetime.combine(d, t))


@receiver(post_save, sender=Booking)
def stay_pass(sender, instance, raw=False, **kwargs):
    b = instance
    if raw:
        return
    if b.status in ("confirmed", "checked_in"):
        prop = b.listing.property
        _make(b, kind="stay", host=b.listing.host, guest_name=b.guest.user.full_name, guest_mobile=b.guest.user.mobile,
              persons=b.guests, purpose=f"Short stay {b.code}",
              destination=f"{prop.sector}, Road {prop.road}, Plot {prop.plot_no}" if prop else b.listing.title,
              valid_from=_aware(b.check_in, time(12, 0)), valid_until=_aware(b.check_out, time(14, 0)), multi_entry=True)
    elif b.status in ("cancelled_guest", "cancelled_host", "declined", "expired"):
        _cancel(b)


@receiver(post_save, sender=ServiceRequest)
def service_pass(sender, instance, raw=False, **kwargs):
    r = instance
    if raw or not r.chosen_id:
        return
    if r.status in ("accepted", "on_the_way", "in_progress"):
        name = r.chosen.company_name or r.chosen.display_name
        if r.technician_id:
            name = f"{r.technician.name} ({name})"
        _make(r, kind="service", host=r.owner, guest_name=name, guest_mobile=r.chosen.user.mobile,
              purpose=f"{r.category.name}: {r.title}", destination=f"{r.sector}, {r.address}",
              valid_from=_aware(r.preferred_date, time(7, 0)),
              valid_until=_aware(r.preferred_date + timedelta(days=1), time(21, 0)), multi_entry=True)
    elif r.status in ("cancelled", "expired"):
        _cancel(r)
