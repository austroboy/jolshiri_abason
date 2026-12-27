"""Short-stay rules: price, availability, holds, payment, cancellation, release, deposit and payouts."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.urls import reverse
from django.utils import timezone

from core.notify import notify
from payments import services as pay
from payments.models import Payment

from .models import (POLICY_RULES, BlockedDate, Booking, HostPenalty, Payout, StayListing, StayReview, StaySetting)

Q2 = Decimal("0.01")
WEEKEND = (4, 5)  # Friday and Saturday


class StayError(Exception):
    pass


def daterange(a, b):
    d = a
    while d < b:
        yield d
        d += timedelta(days=1)


# ------------------------------------------------------------------ price

def night_price(listing, day, seasons=None):
    for s in seasons if seasons is not None else listing.seasons.all():
        if s.start <= day <= s.end:
            return s.price
    if day.weekday() in WEEKEND and listing.weekend_price:
        return listing.weekend_price
    return listing.base_price


def quote(listing, check_in, check_out, guests):
    nights = (check_out - check_in).days
    if nights <= 0:
        raise StayError("Check-out must be after check-in.")
    seasons = list(listing.seasons.all())
    per_night = [(d, night_price(listing, d, seasons)) for d in daterange(check_in, check_out)]
    nightly = sum((p for _d, p in per_night), Decimal("0"))
    pct = listing.monthly_discount if nights >= 28 and listing.monthly_discount else \
        (listing.weekly_discount if nights >= 7 else Decimal("0"))
    discount = (nightly * pct / 100).quantize(Q2)
    extra = max(0, guests - listing.extra_guest_after) * listing.extra_guest_fee * nights
    stay_total = nightly - discount + listing.cleaning_fee + extra
    return {"nights": nights, "per_night": per_night, "nightly_total": nightly, "discount": discount,
            "discount_pct": pct, "cleaning_fee": listing.cleaning_fee, "extra_guest_total": extra,
            "stay_total": stay_total, "deposit": listing.security_deposit,
            "pay_now": stay_total + listing.security_deposit}


# ------------------------------------------------------------------ availability

def active_bookings(listing):
    now = timezone.now()
    return listing.bookings.filter(Q(status__in=["requested", "confirmed", "checked_in"]) |
                                   Q(status="held", hold_expires_at__gt=now))


def occupancy(listing, start, end, exclude=None):
    """{date: units taken} including the cleaning gap after each stay."""
    taken = {}
    qs = active_bookings(listing).filter(check_in__lt=end + timedelta(days=listing.prep_days),
                                         check_out__gt=start - timedelta(days=listing.prep_days))
    if exclude:
        qs = qs.exclude(pk=exclude.pk)
    for b in qs:
        for d in daterange(b.check_in, b.check_out + timedelta(days=listing.prep_days)):
            taken[d] = taken.get(d, 0) + 1
    for blk in listing.blocks.filter(start__lt=end, end__gt=start):
        for d in daterange(blk.start, blk.end):
            taken[d] = listing.units
    return taken


def is_available(listing, check_in, check_out, exclude=None):
    taken = occupancy(listing, check_in, check_out, exclude)
    return all(taken.get(d, 0) < listing.units for d in daterange(check_in, check_out))


def validate_request(listing, check_in, check_out, guests):
    today = timezone.localdate()
    nights = (check_out - check_in).days
    if check_in < today + timedelta(days=listing.advance_notice_days):
        raise StayError(f"Book at least {listing.advance_notice_days} day(s) ahead." if listing.advance_notice_days
                        else "Check-in cannot be in the past.")
    if nights < listing.min_nights:
        raise StayError(f"Minimum stay is {listing.min_nights} night(s).")
    if nights > listing.max_nights:
        raise StayError(f"Maximum stay is {listing.max_nights} nights.")
    if guests < 1 or guests > listing.max_guests:
        raise StayError(f"This place takes up to {listing.max_guests} guests.")


def month_grid(listing, year, month):
    """Weeks of (date or None, state) for the calendar: free, taken, past or blocked."""
    import calendar
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1]) + timedelta(days=1)
    taken = occupancy(listing, first, last)
    today = timezone.localdate()
    weeks = []
    for week in calendar.Calendar(firstweekday=5).monthdatescalendar(year, month):  # Saturday first
        row = []
        for d in week:
            if d.month != month:
                row.append((None, ""))
            elif d < today:
                row.append((d, "past"))
            else:
                row.append((d, "taken" if taken.get(d, 0) >= listing.units else "free"))
        weeks.append(row)
    return weeks


# ------------------------------------------------------------------ booking

@transaction.atomic
def hold(listing, guest, check_in, check_out, guests, message=""):
    """Lock the dates for a few minutes while the guest pays (SRS STG-04)."""
    listing = StayListing.objects.select_for_update().get(pk=listing.pk)
    if listing.status != StayListing.Status.ACTIVE:
        raise StayError("This place is not taking bookings.")
    if not guest.is_paid_active:
        raise StayError("Booking needs an active, paid registration.")
    if guest.user_id == listing.host.user_id:
        raise StayError("You cannot book your own place.")
    validate_request(listing, check_in, check_out, guests)
    if not is_available(listing, check_in, check_out):
        raise StayError("Sorry, these dates are no longer available.")
    q = quote(listing, check_in, check_out, guests)
    cfg = StaySetting.load()
    b = Booking.objects.create(
        listing=listing, guest=guest, check_in=check_in, check_out=check_out, guests=guests, message=message,
        hold_expires_at=timezone.now() + timedelta(minutes=cfg.hold_minutes),
        nights=q["nights"], nightly_total=q["nightly_total"], discount=q["discount"], cleaning_fee=q["cleaning_fee"],
        extra_guest_total=q["extra_guest_total"], stay_total=q["stay_total"], deposit=q["deposit"],
        total_paid=q["pay_now"], commission_pct=cfg.commission_pct, cancellation_policy=listing.cancellation_policy,
        deposit_status="held" if q["deposit"] else "none")
    p = pay.create_payment(profile=guest, purpose=Payment.Purpose.BOOKING, amount=q["pay_now"], target=b,
                           description=f"Stay {b.code}: {listing.title}, {check_in:%d %b} to {check_out:%d %b}")
    b.payment = p
    b.save(update_fields=["payment"])
    return b


@pay.register_effect(Payment.Purpose.BOOKING)
def booking_paid(payment):
    b = Booking.objects.select_for_update().select_related("listing").get(pk=payment.target_id)
    if b.status != Booking.Status.HELD:
        return
    # A late payment is still accepted if the dates are free; otherwise it is refunded in full.
    if not is_available(b.listing, b.check_in, b.check_out, exclude=b):
        b.status = Booking.Status.EXPIRED
        b.save(update_fields=["status"])
        transaction.on_commit(lambda: _refund_all(b, "Dates were taken before payment arrived"))
        return
    url = reverse("stays:booking", args=[b.pk])
    if b.listing.instant_book:
        b.status = Booking.Status.CONFIRMED
        notify(b.listing.host, "New booking", f"{b.guest.user.full_name} booked \"{b.listing.title}\" from "
               f"{b.check_in:%d %b} to {b.check_out:%d %b}.", url)
        notify(b.guest, "Booking confirmed", f"Your stay {b.code} is confirmed. Add the names and ID of all adult guests "
               "before arrival.", url)
    else:
        b.status = Booking.Status.REQUESTED
        b.respond_by = timezone.now() + timedelta(hours=b.listing.approval_hours)
        notify(b.listing.host, "Booking request", f"{b.guest.user.full_name} asks to stay at \"{b.listing.title}\". "
               f"Please answer by {timezone.localtime(b.respond_by):%d %b, %I:%M %p}.", url)
    b.save()


def _refund_all(b, reason):
    p = b.payment
    if p and p.status in (Payment.Status.PAID, Payment.Status.PART_REFUNDED):
        amount = pay.refundable_amount(p)
        if amount > 0:
            pay.issue_refund(p, amount, reason)
            b.refund_amount = amount
            b.save(update_fields=["refund_amount"])


@transaction.atomic
def host_answer(b, accept):
    if b.status != Booking.Status.REQUESTED:
        raise StayError("This request has already been answered.")
    url = reverse("stays:booking", args=[b.pk])
    if accept:
        b.status = Booking.Status.CONFIRMED
        b.save(update_fields=["status"])
        notify(b.guest, "Booking accepted", f"Your stay {b.code} at \"{b.listing.title}\" is confirmed.", url)
    else:
        b.status = Booking.Status.DECLINED
        b.cancelled_at = timezone.now()
        b.save(update_fields=["status", "cancelled_at"])
        transaction.on_commit(lambda: _refund_all(b, "Host declined the request"))
        notify(b.guest, "Booking declined", f"The host could not accept {b.code}. Your full payment is being refunded.", url)


def refund_for_guest_cancel(b, today=None):
    """(refund of stay, kept stay) by the policy in force when booked."""
    today = today or timezone.localdate()
    days_before = (b.check_in - today).days
    pct = 0
    for min_days, p in POLICY_RULES[b.cancellation_policy]:
        if days_before >= min_days:
            pct = p
            break
    # Cleaning is refunded in full when the stay has not started.
    nightly_part = b.stay_total - b.cleaning_fee
    refund_stay = (nightly_part * Decimal(pct) / 100).quantize(Q2) + (b.cleaning_fee if days_before >= 0 else 0)
    return refund_stay, b.stay_total - refund_stay, pct


@transaction.atomic
def cancel_by_guest(b, reason=""):
    if b.status not in ("held", "requested", "confirmed"):
        raise StayError("This booking can no longer be cancelled here.")
    if b.status == "held":
        b.status = Booking.Status.EXPIRED
        b.save(update_fields=["status"])
        return Decimal("0")
    if b.status == "requested":
        b.status, b.cancelled_at, b.cancel_reason = Booking.Status.CANCELLED_GUEST, timezone.now(), reason
        b.kept_stay_amount = Decimal("0")
        b.save()
        transaction.on_commit(lambda: _refund_all(b, "Guest withdrew the request"))
        return b.total_paid
    refund_stay, kept, _pct = refund_for_guest_cancel(b)
    refund = refund_stay + b.deposit
    b.status, b.cancelled_at, b.cancel_reason = Booking.Status.CANCELLED_GUEST, timezone.now(), reason
    b.kept_stay_amount, b.deposit_status = kept, ("returned" if b.deposit else "none")
    b.refund_amount = refund
    b.save()
    if refund > 0:
        transaction.on_commit(lambda: pay.issue_refund(b.payment, refund, f"Guest cancelled {b.code}"))
    notify(b.listing.host, "Booking cancelled", f"{b.code} was cancelled by the guest.", reverse("stays:booking", args=[b.pk]))
    return refund


@transaction.atomic
def cancel_by_host(b, reason):
    """Full refund to the guest; the dates are blocked and a penalty is recorded (SRS STG-11)."""
    if b.status not in ("requested", "confirmed"):
        raise StayError("This booking can no longer be cancelled.")
    b.status, b.cancelled_at, b.cancel_reason = Booking.Status.CANCELLED_HOST, timezone.now(), reason
    b.kept_stay_amount, b.deposit_status = Decimal("0"), ("returned" if b.deposit else "none")
    b.save()
    BlockedDate.objects.create(listing=b.listing, start=b.check_in, end=b.check_out, reason=f"Host cancelled {b.code}",
                               source="penalty")
    pct = StaySetting.load().host_cancel_penalty_pct
    if pct:
        HostPenalty.objects.create(host=b.listing.host, booking=b, amount=(b.stay_total * pct / 100).quantize(Q2))
    transaction.on_commit(lambda: _refund_all(b, "Host cancelled"))
    notify(b.guest, "Your host cancelled", f"We are sorry: the host cancelled {b.code}. Your full payment is being "
           "refunded. Other places for the same dates are shown on the site.", reverse("stays:search"))


def change_quote(b, check_in, check_out, guests):
    if b.status != "confirmed" or b.check_in <= timezone.localdate():
        raise StayError("Dates can be changed only for a confirmed stay that has not started.")
    validate_request(b.listing, check_in, check_out, guests)
    if not is_available(b.listing, check_in, check_out, exclude=b):
        raise StayError("The new dates are not available.")
    q = quote(b.listing, check_in, check_out, guests)
    return q, q["stay_total"] - b.stay_total


@transaction.atomic
def apply_change(b, check_in, check_out, guests, q):
    old = b.stay_total
    b.check_in, b.check_out, b.guests = check_in, check_out, guests
    for f in ("nights", "nightly_total", "discount", "cleaning_fee", "extra_guest_total", "stay_total"):
        setattr(b, f, q[f])
    b.save()
    return old


@pay.register_effect("other")
def _other_effect(payment):
    """Price difference for a changed stay."""
    target = payment.target
    if isinstance(target, Booking):
        data = payment.gateway_data.get("change") or {}
        if data:
            q = quote(target.listing, date.fromisoformat(data["in"]), date.fromisoformat(data["out"]), data["guests"])
            apply_change(target, date.fromisoformat(data["in"]), date.fromisoformat(data["out"]), data["guests"], q)
            target.total_paid += payment.amount
            target.save(update_fields=["total_paid"])


# ------------------------------------------------------------------ after the stay

def release_due(now=None):
    """Mark started stays as checked in and release the host's share after the set hours (SRS STY-07)."""
    now = now or timezone.now()
    hours = StaySetting.load().release_hours
    n = 0
    for b in Booking.objects.filter(status="confirmed", check_in__lte=timezone.localdate(now)).select_related("listing"):
        if b.checkin_dt + timedelta(hours=hours) <= now:
            b.status, b.checked_in_at, b.released_at = Booking.Status.CHECKED_IN, b.checkin_dt, now
            b.save(update_fields=["status", "checked_in_at", "released_at"])
            n += 1
    for b in Booking.objects.filter(status="checked_in", check_out__lt=timezone.localdate(now)):
        b.status = Booking.Status.COMPLETED
        b.save(update_fields=["status"])
        notify(b.guest, "How was your stay?", f"Please review your stay {b.code}.", reverse("stays:booking", args=[b.pk]))
    for b in Booking.objects.filter(status="cancelled_guest", released_at__isnull=True, kept_stay_amount__gt=0):
        b.released_at = now
        b.save(update_fields=["released_at"])
    return n


def return_deposits(now=None):
    """Refund deposits automatically when no damage claim is made in time (SRS STG-10)."""
    now = now or timezone.now()
    days = StaySetting.load().deposit_claim_days
    n = 0
    for b in Booking.objects.filter(status="completed", deposit_status="held", deposit__gt=0,
                                    check_out__lte=timezone.localdate(now) - timedelta(days=days)):
        with transaction.atomic():
            pay.issue_refund(b.payment, b.deposit, f"Deposit returned for {b.code}")
            b.deposit_status = "returned"
            b.save(update_fields=["deposit_status"])
            n += 1
    return n


def settle_claim(b, amount_to_host, officer):
    amount_to_host = min(Decimal(amount_to_host), b.deposit, b.deposit_claim)
    rest = b.deposit - amount_to_host
    with transaction.atomic():
        b.deposit_to_host, b.deposit_status = amount_to_host, "settled"
        b.save(update_fields=["deposit_to_host", "deposit_status"])
        if rest > 0:
            pay.issue_refund(b.payment, rest, f"Deposit balance for {b.code}", officer)
    notify(b.guest, "Damage claim decided", f"For {b.code}: BDT {amount_to_host} paid to the host, BDT {rest} refunded to you.")
    notify(b.listing.host, "Damage claim decided", f"For {b.code}: BDT {amount_to_host} added to your next payout.")


def expire_stale(now=None):
    now = now or timezone.now()
    n = Booking.objects.filter(status="held", hold_expires_at__lt=now - timedelta(minutes=30)).update(status="expired")
    for b in Booking.objects.filter(status="requested", respond_by__lt=now):
        host_answer(b, False)
        n += 1
    return n


def publish_reviews(now=None):
    now = now or timezone.now()
    days = StaySetting.load().review_days
    for b in Booking.objects.filter(reviews__published=False).distinct():
        revs = list(b.reviews.all())
        if len(revs) >= 2 or any(r.created_at < now - timedelta(days=days) for r in revs):
            StayReview.objects.filter(booking=b).update(published=True)
    for listing in StayListing.objects.all():
        agg = StayReview.objects.filter(booking__listing=listing, about_host=True, published=True, hidden=False)
        vals = [r.overall for r in agg]
        listing.review_count = len(vals)
        listing.rating = (Decimal(sum(vals)) / len(vals)).quantize(Q2) if vals else None
        listing.save(update_fields=["review_count", "rating"])


# ------------------------------------------------------------------ payouts

def payable_bookings(host):
    return Booking.objects.filter(listing__host=host, released_at__isnull=False, payout__isnull=True)\
        .filter(Q(status__in=["checked_in", "completed", "cancelled_guest"]))\
        .exclude(deposit_status="claimed")


def host_balance(host):
    total = sum((b.host_share for b in payable_bookings(host)), Decimal("0"))
    penalties = HostPenalty.objects.filter(host=host, settled_in__isnull=True).aggregate(s=Sum("amount"))["s"] or 0
    return total, Decimal(penalties)


@transaction.atomic
def prepare_payout(host, staff):
    acc = getattr(host, "payout_account", None)
    if not acc:
        raise StayError("The host has not added a payout account.")
    if acc.in_cooling:
        raise StayError("The payout account was changed recently. Wait until the safety period ends.")
    if not acc.name_checked:
        raise StayError("Check the account name against the host's verified identity first.")
    bookings = list(payable_bookings(host))
    gross, penalties = host_balance(host)
    amount = gross - penalties
    if amount <= 0:
        raise StayError("Nothing to pay.")
    p = Payout.objects.create(host=host, amount=amount, prepared_by=staff, penalty_deducted=penalties,
                              account_snapshot={"method": acc.method, "name": acc.account_name,
                                                "number": acc.account_number, "bank": acc.bank_name, "branch": acc.branch})
    Booking.objects.filter(pk__in=[b.pk for b in bookings]).update(payout=p)
    HostPenalty.objects.filter(host=host, settled_in__isnull=True).update(settled_in=p)
    return p


def approve_payout(p, staff):
    if p.prepared_by_id == staff.pk:
        raise StayError("A second person must approve a payout.")
    p.status, p.approved_by, p.approved_at = Payout.Status.APPROVED, staff, timezone.now()
    p.save()


def mark_paid(p, reference):
    if p.status != Payout.Status.APPROVED:
        raise StayError("Approve the payout first.")
    p.status, p.paid_at, p.reference = Payout.Status.PAID, timezone.now(), reference
    p.save()
    notify(p.host, "Payout sent", f"BDT {p.amount} has been sent to your {p.account_snapshot.get('method')} account. "
           f"Reference {reference}.")


# ------------------------------------------------------------------ iCal

def ical_export(listing):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Jolshiri Abashon//Stays//EN"]
    for b in active_bookings(listing):
        lines += ["BEGIN:VEVENT", f"UID:{b.code}@jolshiri", f"DTSTART;VALUE=DATE:{b.check_in:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{b.check_out:%Y%m%d}", "SUMMARY:Booked", "END:VEVENT"]
    for blk in listing.blocks.all():
        lines += ["BEGIN:VEVENT", f"UID:block{blk.pk}@jolshiri", f"DTSTART;VALUE=DATE:{blk.start:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{blk.end:%Y%m%d}", "SUMMARY:Not available", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def ical_import(listing, text):
    """Replace blocks that came from another site with the events in this calendar."""
    events, cur = [], {}
    for raw in text.replace("\r\n ", "").splitlines():
        line = raw.strip()
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line.startswith("DTSTART"):
            cur["s"] = line.split(":")[-1][:8]
        elif line.startswith("DTEND"):
            cur["e"] = line.split(":")[-1][:8]
        elif line == "END:VEVENT" and "s" in cur:
            s = datetime.strptime(cur["s"], "%Y%m%d").date()
            e = datetime.strptime(cur.get("e", cur["s"]), "%Y%m%d").date()
            events.append((s, max(e, s + timedelta(days=1))))
    with transaction.atomic():
        listing.blocks.filter(source="ical").delete()
        for s, e in events:
            BlockedDate.objects.create(listing=listing, start=s, end=e, reason="Booked elsewhere", source="ical")
    return len(events)
