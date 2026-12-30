"""Service request rules: fee, invites, quotes, job progress, warranty, reviews and contracts."""
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from core.notify import notify
from payments import services as pay
from payments.models import Payment

from .models import (Invite, JobEvent, MaintenanceContract, ProviderInfo, Quotation, ServiceRequest, ServiceReview)

MAX_SHOPS = 5


class ServiceError(Exception):
    pass


def matching_providers(category, sector, emergency=False):
    qs = Profile.objects.filter(kind="service", status="active", is_verified=True,
                                offerings__category=category, offerings__is_active=True).distinct()
    qs = qs.filter(Q(provider_info__sectors=sector) | Q(provider_info__sectors__isnull=True)).distinct()
    if emergency:
        qs = qs.filter(provider_info__emergency=True)
    return qs.select_related("provider_info").order_by("-provider_info__rating", "-provider_info__jobs_done")


def fee_for(req):
    return req.category.emergency_fee if req.emergency else req.category.request_fee


@transaction.atomic
def submit(req, provider_ids):
    """Create the invites and the fee payment. The request goes out when the fee is paid (SRS SRV-03)."""
    shops = list(matching_providers(req.category, req.sector, req.emergency).filter(pk__in=provider_ids)) if provider_ids \
        else list(matching_providers(req.category, req.sector, req.emergency)[:MAX_SHOPS])
    if not shops:
        raise ServiceError("No verified shop offers this service in your sector yet.")
    for shop in shops[:MAX_SHOPS]:
        Invite.objects.get_or_create(request=req, provider=shop)
    req.fee = fee_for(req)
    req.save(update_fields=["fee"])
    if req.fee <= 0:
        open_request(req)
        return None
    p = pay.create_payment(profile=req.owner, purpose=Payment.Purpose.SERVICE_FEE, amount=req.fee, target=req,
                           description=f"Service request fee: {req.category.name}"
                                       + (" (emergency)" if req.emergency else ""))
    req.payment = p
    req.save(update_fields=["payment"])
    return p


@pay.register_effect(Payment.Purpose.SERVICE_FEE)
def fee_paid(payment):
    req = ServiceRequest.objects.select_for_update().get(pk=payment.target_id)
    if req.status == ServiceRequest.Status.DRAFT:
        open_request(req)


def open_request(req):
    hours = req.category.emergency_response_hours if req.emergency else req.category.response_hours
    req.status = ServiceRequest.Status.OPEN
    req.respond_by = timezone.now() + timedelta(hours=hours)
    req.save(update_fields=["status", "respond_by"])
    JobEvent.objects.create(request=req, status="open", by=req.owner, note="Request sent")
    for inv in req.invites.select_related("provider"):
        notify(inv.provider, ("EMERGENCY: " if req.emergency else "") + "New service request",
               f"{req.category.name} in {req.sector}: {req.title}. Please quote by "
               f"{timezone.localtime(req.respond_by):%d %b, %I:%M %p}.", reverse("services:request", args=[req.pk]))


def decline(req, provider):
    Invite.objects.filter(request=req, provider=provider, status="sent").update(status="declined",
                                                                               responded_at=timezone.now())


@transaction.atomic
def quote(req, provider, form):
    if req.status not in ("open", "quoted"):
        raise ServiceError("This request no longer takes quotes.")
    inv = Invite.objects.filter(request=req, provider=provider).first()
    if not inv:
        raise ServiceError("This request was not sent to you.")
    q = Quotation.objects.filter(request=req, provider=provider).first()
    obj = form.save(commit=False)
    if q:
        obj.pk, obj.created_at = q.pk, q.created_at
    obj.request, obj.provider, obj.status = req, provider, "sent"
    obj.save()
    inv.status, inv.responded_at = Invite.Status.QUOTED, inv.responded_at or timezone.now()
    inv.save()
    _update_response_time(provider)
    if req.status == "open":
        req.status = ServiceRequest.Status.QUOTED
        req.save(update_fields=["status"])
    notify(req.owner, "New quotation", f"{provider.company_name or provider.display_name} quoted BDT {obj.amount} for "
           f'"{req.title}".', reverse("services:request", args=[req.pk]))
    return obj


def _update_response_time(provider):
    rows = Invite.objects.filter(provider=provider, responded_at__isnull=False)[:50]
    mins = [(i.responded_at - i.created_at).total_seconds() / 60 for i in rows]
    if mins:
        info, _c = ProviderInfo.objects.get_or_create(profile=provider)
        info.avg_response_minutes = int(sum(mins) / len(mins))
        info.save(update_fields=["avg_response_minutes"])


@transaction.atomic
def accept(req, q):
    if req.status not in ("quoted", "open") or q.request_id != req.pk:
        raise ServiceError("This quote cannot be accepted.")
    req.status, req.chosen, req.accepted_quote = ServiceRequest.Status.ACCEPTED, q.provider, q
    req.save()
    q.status = "accepted"
    q.save(update_fields=["status"])
    req.quotes.exclude(pk=q.pk).update(status="rejected")
    req.invites.filter(provider=q.provider).update(status="won")
    req.invites.exclude(provider=q.provider).exclude(status="declined").update(status="lost")
    JobEvent.objects.create(request=req, status="accepted", by=req.owner, note=f"Chose {q.provider.display_name}")
    notify(q.provider, "You got the job", f'Your quote for "{req.title}" was accepted. Address: {req.address}, {req.sector}.',
           reverse("services:request", args=[req.pk]))
    for other in req.quotes.exclude(pk=q.pk).select_related("provider"):
        notify(other.provider, "Quotation not chosen", f'Thank you for quoting on "{req.title}".')


def advance(req, provider, new_status, code="", technician=None, note=""):
    """Shop moves the job forward. A correct completion code from the owner confirms it at once (SRS SRV-11)."""
    if req.chosen_id != provider.pk:
        raise ServiceError("This job is not yours.")
    allowed = {"accepted": ["on_the_way", "in_progress"], "on_the_way": ["in_progress"], "in_progress": ["done"]}
    if new_status not in allowed.get(req.status, []):
        raise ServiceError("This step is not possible now.")
    if technician:
        req.technician = technician
    req.status = new_status
    if new_status == "done":
        req.completed_at = timezone.now()
        if code and code.strip() == req.completion_code:
            return confirm(req, by=provider, note="Confirmed with the owner's code")
    req.save()
    JobEvent.objects.create(request=req, status=new_status, by=provider, note=note)
    msg = {"on_the_way": "The technician is on the way", "in_progress": "Work has started",
           "done": "The shop marked the job as done. Please confirm."}[new_status]
    notify(req.owner, msg, f'"{req.title}"' + (f" · {req.technician.name}, {req.technician.phone}" if req.technician else ""),
           reverse("services:request", args=[req.pk]))
    return req


def confirm(req, by=None, note=""):
    if req.status not in ("done", "in_progress", "on_the_way", "accepted"):
        raise ServiceError("Nothing to confirm.")
    req.status = ServiceRequest.Status.CONFIRMED
    req.completed_at = req.completed_at or timezone.now()
    days = req.accepted_quote.warranty_days if req.accepted_quote else 0
    req.warranty_until = timezone.localdate() + timedelta(days=days) if days else None
    req.save()
    JobEvent.objects.create(request=req, status="confirmed", by=by or req.owner, note=note or "Owner confirmed")
    info, _c = ProviderInfo.objects.get_or_create(profile=req.chosen)
    info.jobs_done = ServiceRequest.objects.filter(chosen=req.chosen, status="confirmed").count()
    info.save(update_fields=["jobs_done"])
    notify(req.chosen, "Job confirmed", f'"{req.title}" is complete.', reverse("services:request", args=[req.pk]))
    return req


@transaction.atomic
def cancel(req, reason):
    if req.status in ("confirmed", "cancelled", "expired", "done"):
        raise ServiceError("This request cannot be cancelled now.")
    refunded = Decimal("0")
    if req.status in ("open",) and req.payment and req.payment.status == "paid" \
            and not req.invites.filter(status="quoted").exists():
        refunded = pay.refundable_amount(req.payment)
        transaction.on_commit(lambda: pay.issue_refund(req.payment, refunded, "Cancelled before any shop answered"))
    was = req.status
    req.status, req.cancel_reason = ServiceRequest.Status.CANCELLED, reason
    req.save()
    JobEvent.objects.create(request=req, status="cancelled", by=req.owner, note=reason)
    if req.chosen and was in ("accepted", "on_the_way", "in_progress"):
        notify(req.chosen, "Job cancelled", f'The owner cancelled "{req.title}". Reason: {reason}')
    return refunded


def expire_unanswered(now=None):
    """Refund the fee when no shop quotes in time (SRS SRV-09)."""
    now = now or timezone.now()
    n = 0
    for req in ServiceRequest.objects.filter(status="open", respond_by__lt=now):
        with transaction.atomic():
            req.status = ServiceRequest.Status.EXPIRED
            req.save(update_fields=["status"])
            JobEvent.objects.create(request=req, status="expired", note="No shop answered in time")
            if req.payment and req.payment.status == "paid":
                pay.issue_refund(req.payment, pay.refundable_amount(req.payment), "No shop answered in time")
            notify(req.owner, "No shop answered", f'No shop answered "{req.title}" in time. Your fee has been refunded. '
                   "You can send the request again.", reverse("services:request", args=[req.pk]))
            n += 1
    return n


@transaction.atomic
def revisit(req, text):
    """Free return visit inside the warranty (SRS SRV-12)."""
    if req.status != "confirmed" or not req.in_warranty:
        raise ServiceError("A free revisit is possible only within the warranty period.")
    child = ServiceRequest.objects.create(
        owner=req.owner, category=req.category, property=req.property, sector=req.sector, address=req.address,
        title=f"Warranty revisit: {req.title}"[:140], description=text, preferred_date=timezone.localdate() + timedelta(days=1),
        status=ServiceRequest.Status.ACCEPTED, chosen=req.chosen, revisit_of=req, fee=0)
    Invite.objects.create(request=child, provider=req.chosen, status="won")
    q = Quotation.objects.create(request=child, provider=req.chosen, amount=0, arrival="As soon as possible",
                                 warranty_days=0, status="accepted", details="Free warranty revisit")
    child.accepted_quote = q
    child.save(update_fields=["accepted_quote"])
    JobEvent.objects.create(request=child, status="accepted", by=req.owner, note="Warranty revisit")
    notify(req.chosen, "Warranty revisit requested", f'The fault on "{req.title}" has returned: {text}',
           reverse("services:request", args=[child.pk]))
    return child


def save_review(req, author, form):
    if req.status != "confirmed" or req.owner_id != author.pk or hasattr(req, "review"):
        raise ServiceError("You can review once, after the job is complete.")
    r = form.save(commit=False)
    r.request, r.provider, r.author = req, req.chosen, author
    r.save()
    refresh_rating(req.chosen)
    return r


def refresh_rating(provider):
    agg = ServiceReview.objects.filter(provider=provider, hidden=False).aggregate(a=Avg("overall"), n=Count("id"))
    info, _c = ProviderInfo.objects.get_or_create(profile=provider)
    info.rating = Decimal(str(agg["a"])).quantize(Decimal("0.01")) if agg["a"] else None
    info.review_count = agg["n"]
    info.save(update_fields=["rating", "review_count"])


def schedule_contract_visits(today=None):
    """Create the next visit of each active maintenance contract a week ahead."""
    today = today or timezone.localdate()
    n = 0
    for c in MaintenanceContract.objects.filter(status="active", next_visit__isnull=False,
                                                next_visit__lte=today + timedelta(days=7)):
        if c.next_visit > c.end:
            c.status = "ended"
            c.save(update_fields=["status"])
            continue
        sector = c.property.sector if c.property else c.owner.properties.first().sector
        req = ServiceRequest.objects.create(
            owner=c.owner, category=c.category, property=c.property, sector=sector,
            address=f"Road {c.property.road}, Plot {c.property.plot_no}" if c.property else "",
            title=f"Scheduled maintenance: {c.category.name}", description=c.scope,
            preferred_date=c.next_visit, status=ServiceRequest.Status.ACCEPTED, chosen=c.provider, contract=c, fee=0)
        Invite.objects.create(request=req, provider=c.provider, status="won")
        JobEvent.objects.create(request=req, status="accepted", note="Scheduled under the maintenance contract")
        c.next_visit = c.next_visit + timedelta(days=max(1, 365 // max(1, c.visits_per_year)))
        c.save(update_fields=["next_visit"])
        notify(c.provider, "Scheduled maintenance visit", f"{c.category.name} visit due on {req.preferred_date:%d %b}.",
               reverse("services:request", args=[req.pk]))
        n += 1
    return n


def decorate(profiles, current=None):
    """Adds .cats (categories offered), .tone (colour of the main group) and .from_offer (cheapest price) for cards."""
    from . import catalog
    for sp in profiles:
        seen = []
        for o in sp.offerings.all():
            if o.is_active and o.category not in seen:
                seen.append(o.category)
        if current and current in seen:
            seen.remove(current)
            seen.insert(0, current)
        sp.cats = seen
        sp.tone = catalog.meta(seen[0].group if seen else "home")
        prices = [o for o in sp.offerings.all() if o.is_active and (not current or o.category_id == current.pk)]
        sp.from_offer = min(prices, key=lambda o: o.price_from) if prices else None
    return profiles
