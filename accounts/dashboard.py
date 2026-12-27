"""Figures and to-do items for each dashboard. Later modules add to this."""
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.utils.translation import gettext as _


def _url(name, *args):
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        return "#"


def build(request, profile):
    stats, todo = {}, []
    from verification.services import current_request
    req = current_request(profile, create=False)
    if not profile.is_verified and profile.status != "payment_pending":
        if req is None or req.status in ("draft", "needs_more"):
            todo.append({"icon": "shield", "text": _("Upload and submit your documents"), "url": _url("verification:mine")})
    if profile.kind == "owner":
        from listings.models import Property
        props = profile.properties.all()
        stats["total"] = props.count()
        stats["live"] = props.filter(status=Property.Status.PUBLISHED).count()
        for p in props.filter(status__in=["draft", "rejected"])[:3]:
            todo.append({"icon": "building", "text": _("Finish and submit: %(t)s") % {"t": p.title},
                         "url": _url("listings:photos", p.pk)})
        for p in props.filter(status="published"):
            if p.needs_confirmation:
                todo.append({"icon": "calendar", "text": _("Confirm still available: %(t)s") % {"t": p.title},
                             "url": _url("listings:my_properties")})
    if profile.kind == "visitor":
        stats["saved"] = request.user.saved_properties.count()
    from django.db.models import Q
    from bidding.models import Bid, Milestone, SiteVisit, Tender
    if profile.kind == "owner":
        tenders = list(profile.tenders.all())
        for t in tenders:
            t.refresh_state()
        stats["new_bids"] = Bid.objects.filter(tender__owner=profile, tender__status="open").exclude(status="withdrawn").count()
        for t in tenders:
            if t.status == "closed":
                todo.append({"icon": "hammer", "text": _("Tender closed: compare bids and award: %(t)s") % {"t": t.title},
                             "url": _url("bidding:tender", t.pk)})
        for m in Milestone.objects.filter(project__owner=profile, status="submitted").select_related("project"):
            todo.append({"icon": "layers", "text": _("Accept milestone: %(m)s") % {"m": m.title},
                         "url": _url("bidding:project", m.project_id)})
        n = SiteVisit.objects.filter(property__owner=profile, status="requested").count()
        if n:
            todo.append({"icon": "calendar", "text": _("%(n)s site visit request(s) to answer") % {"n": n},
                         "url": _url("bidding:visits")})
    if profile.kind == "developer":
        from bidding.services import open_tenders_for
        bids = profile.bids.all()
        stats.update(open_tenders=open_tenders_for(profile).count(), bids=bids.exclude(status="withdrawn").count(),
                     shortlisted=bids.filter(status="shortlisted").count(), won=bids.filter(status="awarded").count())
        for b in bids.filter(status="shortlisted", tender__status="bafo").select_related("tender"):
            todo.append({"icon": "hammer", "text": _("Send final offer: %(t)s") % {"t": b.tender.title},
                         "url": _url("bidding:tender", b.tender_id)})
        for m in Milestone.objects.filter(project__developer=profile, status="queried").select_related("project"):
            todo.append({"icon": "layers", "text": _("Owner queried: %(m)s") % {"m": m.title},
                         "url": _url("bidding:project", m.project_id)})
    from stays.models import Booking
    if profile.kind == "owner":
        from decimal import Decimal
        today = timezone.localdate()
        ms = today.replace(day=1)
        stats["stay_month"] = sum((b.host_share for b in Booking.objects.filter(
            listing__host=profile, status__in=["confirmed", "checked_in", "completed"], check_in__gte=ms)), Decimal("0"))
        for b in Booking.objects.filter(listing__host=profile, status="requested"):
            todo.append({"icon": "bed", "text": _("Answer booking request %(c)s") % {"c": b.code}, "url": _url("stays:booking", b.pk)})
    mine = Booking.objects.filter(guest=profile, status__in=["confirmed", "requested"], check_out__gte=timezone.localdate())
    stats["upcoming_stays"] = mine.count()
    for b in mine.filter(status="confirmed"):
        if b.guest_list.count() == 0:
            todo.append({"icon": "user", "text": _("Add guest IDs for stay %(c)s") % {"c": b.code}, "url": _url("stays:booking", b.pk)})
    for b in Booking.objects.filter(guest=profile, status="completed").exclude(reviews__author=profile)[:3]:
        todo.append({"icon": "heart", "text": _("Review your stay %(c)s") % {"c": b.code}, "url": _url("stays:booking", b.pk)})
    from services.models import Invite, ServiceRequest
    if profile.kind == "owner":
        reqs = ServiceRequest.objects.filter(owner=profile)
        stats["open_requests"] = reqs.exclude(status__in=["confirmed", "cancelled", "expired", "draft"]).count()
        for r in reqs.filter(status="quoted"):
            todo.append({"icon": "wrench", "text": _("Quotes received: %(t)s") % {"t": r.title}, "url": _url("services:request", r.pk)})
        for r in reqs.filter(status="done"):
            todo.append({"icon": "check", "text": _("Confirm the job is done: %(t)s") % {"t": r.title}, "url": _url("services:request", r.pk)})
    if profile.kind == "service":
        from services.models import ProviderInfo
        inv = Invite.objects.filter(provider=profile)
        stats["new_requests"] = inv.filter(status="sent", request__status__in=["open", "quoted"]).count()
        jobs = ServiceRequest.objects.filter(chosen=profile)
        stats["jobs_today"] = jobs.filter(preferred_date=timezone.localdate()).exclude(status__in=["confirmed", "cancelled"]).count()
        info = ProviderInfo.objects.filter(profile=profile).first()
        stats["rating"] = info.rating if info and info.rating else None
        won = jobs.exclude(status="cancelled").count()
        stats["completion"] = round(100 * jobs.filter(status="confirmed").count() / won) if won else None
        if stats["new_requests"]:
            todo.append({"icon": "inbox", "text": _("%(n)s new request(s) to quote") % {"n": stats["new_requests"]},
                         "url": _url("services:provider_requests")})
        if not profile.offerings.exists():
            todo.append({"icon": "wrench", "text": _("Add your services and guide prices"), "url": _url("services:my_services")})
    if profile.kind in ("visitor", "owner"):
        for v in SiteVisit.objects.filter(visitor=profile, status="rescheduled"):
            todo.append({"icon": "calendar", "text": _("Owner suggested a new visit time"), "url": _url("bidding:visits")})
    return {"stats": stats, "todo": todo}
