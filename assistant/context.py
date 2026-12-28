"""What Jolshiri One may know about the person asking.

Only what helps answer "my" questions, and nothing private: no NID, phone, email, address or payment details.
(On Gemini's free tier Google may read prompts, so this stays deliberately small.)
"""
from django.utils import timezone


def audience(request):
    user = request.user
    if not user.is_authenticated:
        return "guest"
    if user.is_staff or user.groups.exists():
        return "staff"
    p = active(request)
    return p.kind if p else "member"


def active(request):
    p = getattr(request, "active_profile", None)
    if p is None and request.user.is_authenticated:
        p = request.user.profiles.filter(status__in=["active", "grace"]).first() or request.user.profiles.first()
    return p


def first_name(user):
    name = (user.full_name or "").strip()
    return name.split()[0] if name else ""


def summary(request):
    """A few short lines in English for the model, plus facts for local answers."""
    user = request.user
    aud = audience(request)
    if aud == "guest":
        return aud, [], {}
    lines, facts = [f"The person is a logged-in member called {first_name(user) or 'member'}."], {}
    p = active(request)
    if aud == "staff":
        lines.append("They are staff of the platform. " + _staff_queues(user))
    if p:
        lines.append(f"Active account: {p.get_kind_display()} ({p.get_status_display()})"
                     + (", verified." if p.is_verified else ", not verified yet."))
        m = p.memberships.order_by("-ends_at").first()
        if m:
            end = timezone.localtime(m.ends_at).date()
            days = (end - timezone.localdate()).days
            facts["valid_until"], facts["days_left"] = end, days
            lines.append(f"Registration valid until {end:%d %B %Y} ({days} days left).")
        others = [x.get_kind_display() for x in user.profiles.exclude(pk=p.pk)] if hasattr(user, "profiles") else []
        if others:
            lines.append("They also have: " + ", ".join(others) + " account(s).")
        lines += _by_kind(p)
    return aud, lines, facts


def _staff_queues(user):
    from bidding.models import Tender
    from listings.models import Property
    from stays.models import StayListing
    from verification.models import VerificationRequest
    bits = []
    if user.has_perm("verification.decide_verification"):
        bits.append(f"{VerificationRequest.objects.filter(status='submitted').count()} accounts waiting for verification")
    if user.has_perm("listings.review_property"):
        bits.append(f"{Property.objects.filter(status='in_review').count()} listings waiting for review")
    if user.has_perm("bidding.review_tender"):
        bits.append(f"{Tender.objects.filter(status='in_review').count()} tenders waiting")
    if user.has_perm("stays.review_stay"):
        bits.append(f"{StayListing.objects.filter(status='in_review').count()} stays waiting for approval")
    return ("Queues now: " + "; ".join(bits) + ".") if bits else ""


def _by_kind(p):
    today = timezone.localdate()
    out = []
    if p.kind == "owner":
        props = list(p.properties.order_by("-created_at")[:6])
        if props:
            out.append("Their properties: " + "; ".join(f"{x.title} ({x.get_status_display()})" for x in props) + ".")
        from stays.models import Booking
        nxt = Booking.objects.filter(listing__host=p, check_in__gte=today, status__in=["confirmed", "requested"])\
            .order_by("check_in").first()
        if nxt:
            out.append(f"Next guest arrives {nxt.check_in:%d %B} at {nxt.listing.title} ({nxt.get_status_display()}).")
        from bidding.models import Tender
        open_t = Tender.objects.filter(owner=p, status="open").count()
        if open_t:
            out.append(f"They have {open_t} open tender(s).")
    elif p.kind == "visitor":
        from stays.models import Booking
        b = Booking.objects.filter(guest=p, check_out__gte=today).exclude(
            status__in=["cancelled_guest", "cancelled_host", "expired"]).order_by("check_in").first()
        if b:
            out.append(f"Upcoming stay: {b.listing.title}, {b.check_in:%d %B} to {b.check_out:%d %B} ({b.get_status_display()}).")
        n = p.user.saved_properties.count()
        if n:
            out.append(f"They have saved {n} properties.")
    elif p.kind == "developer":
        bids = list(p.bids.select_related("tender").order_by("-created_at")[:4])
        if bids:
            out.append("Their bids: " + "; ".join(f"{b.tender.title} ({b.get_status_display()})" for b in bids) + ".")
    elif p.kind == "service":
        from services.models import Invite
        n = Invite.objects.filter(provider=p, request__status__in=["open", "quoted"]).count()
        out.append(f"{n} service request(s) are waiting for their quote.")
    return out
