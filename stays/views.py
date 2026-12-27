import csv
from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.decorators import profile_required
from accounts.models import Profile
from core.images import clean_image
from core.models import Sector
from core.notify import notify
from core.staff import staff_required
from listings.models import Property
from payments import services as pay
from payments.models import Payment
from payments.sslcommerz import GatewayError

from . import services
from .forms import (BlockForm, ClaimForm, DatesForm, GuestForm, PayoutAccountForm, PhotoForm, ReviewForm, SeasonForm,
                    StayListingForm)
from .models import (POLICY_TEXT, Amenity, Booking, BookingGuest, PayoutAccount, Payout, StayIssue, StayListing,
                     StayPhoto, StayReview, StaySetting)
from .services import StayError


def _dates(request):
    ci, co = parse_date(request.GET.get("check_in") or ""), parse_date(request.GET.get("check_out") or "")
    try:
        g = max(1, int(request.GET.get("guests") or 1))
    except ValueError:
        g = 1
    return ci, co, g


# ------------------------------------------------------------------ guests


def search(request):
    qs = StayListing.objects.filter(status="active", property__sector__stays_enabled=True)\
        .select_related("property__sector").prefetch_related("photos", "property__photos")
    ci, co, guests = _dates(request)
    sector = request.GET.get("sector")
    if sector and sector.isdigit():
        qs = qs.filter(property__sector_id=sector)
    qs = qs.filter(max_guests__gte=guests)
    if request.GET.get("bedrooms", "").isdigit():
        qs = qs.filter(bedrooms__gte=int(request.GET["bedrooms"]))
    if request.GET.get("max_price", "").isdigit():
        qs = qs.filter(base_price__lte=int(request.GET["max_price"]))
    am = [int(a) for a in request.GET.getlist("amenity") if a.isdigit()]
    for a in am:
        qs = qs.filter(amenities=a)
    items = list(qs)
    if ci and co and co > ci:
        items = [s for s in items if services.is_available(s, ci, co)]
        for s in items:
            try:
                s.quote = services.quote(s, ci, co, guests)
            except StayError:
                s.quote = None
    page = Paginator(items, 12).get_page(request.GET.get("page"))
    return render(request, "stays/search.html", {
        "page": page, "ci": ci, "co": co, "guests": guests, "sectors": Sector.objects.filter(stays_enabled=True),
        "amenities": Amenity.objects.filter(group__in=["basic", "comfort"]), "chosen": am,
        "qs": request.GET.urlencode()})


def detail(request, pk):
    s = get_object_or_404(StayListing.objects.select_related("property__sector", "host__user"), pk=pk)
    is_host = request.user.is_authenticated and s.host.user_id == request.user.id
    if s.status != "active" and not is_host and not request.user.has_perm("stays.review_stay"):
        raise Http404
    today = timezone.localdate()
    try:
        y, m = map(int, (request.GET.get("m") or f"{today:%Y-%m}").split("-"))
        first = date(y, m, 1)
    except ValueError:
        first = today.replace(day=1)
    second = (first + timedelta(days=32)).replace(day=1)
    months = [(first, services.month_grid(s, first.year, first.month)), (second, services.month_grid(s, second.year, second.month))]
    ci, co, guests = _dates(request)
    form = DatesForm(initial={"check_in": ci, "check_out": co, "guests": guests if guests > 1 else 2})
    reviews = StayReview.objects.filter(booking__listing=s, about_host=True, published=True, hidden=False).select_related("author")[:20]
    return render(request, "stays/detail.html", {
        "s": s, "photos": list(s.photos.all()) or list(s.property.photos.all()), "is_host": is_host, "form": form,
        "months": months, "prev_m": (first - timedelta(days=1)).strftime("%Y-%m"), "next_m": second.strftime("%Y-%m"),
        "reviews": reviews, "can_book": services_can_book(request), "amenity_groups": _amenity_groups(s)})


def services_can_book(request):
    return bool(getattr(request, "profile", None) and request.profile.is_paid_active)


def _amenity_groups(s):
    groups = {}
    for a in s.amenities.all():
        groups.setdefault(a.get_group_display(), []).append(a.name)
    return groups


def quote(request, pk):
    s = get_object_or_404(StayListing, pk=pk, status="active")
    ci, co, guests = _dates(request)
    if not (ci and co):
        return JsonResponse({"error": _("Choose dates.")}, status=400)
    try:
        services.validate_request(s, ci, co, guests)
        if not services.is_available(s, ci, co):
            raise StayError(_("These dates are not available."))
        q = services.quote(s, ci, co, guests)
    except StayError as e:
        return JsonResponse({"error": str(e)}, status=400)
    return JsonResponse({k: str(v) for k, v in q.items() if k != "per_night"} | {
        "avg": str((q["nightly_total"] / q["nights"]).quantize(Decimal("1")))})


@profile_required()
@require_POST
def reserve(request, pk):
    s = get_object_or_404(StayListing, pk=pk)
    form = DatesForm(request.POST)
    if not form.is_valid():
        messages.error(request, _("Choose valid dates and number of guests."))
        return redirect(s.get_absolute_url())
    d = form.cleaned_data
    try:
        b = services.hold(s, request.profile, d["check_in"], d["check_out"], d["guests"], d["message"])
    except StayError as e:
        messages.error(request, str(e))
        if "registration" in str(e):
            return redirect("payments:pay_registration")
        return redirect(f"{s.get_absolute_url()}?check_in={d['check_in']}&check_out={d['check_out']}&guests={d['guests']}")
    return redirect("stays:checkout", pk=b.pk)


@profile_required()
def checkout(request, pk):
    b = get_object_or_404(Booking.objects.select_related("listing__property__sector"), pk=pk, guest=request.profile)
    if b.status != "held":
        return redirect("stays:booking", pk=pk)
    if b.hold_expires_at < timezone.now():
        if not services.is_available(b.listing, b.check_in, b.check_out, exclude=b):
            b.status = "expired"
            b.save(update_fields=["status"])
            messages.error(request, _("Your hold ended and the dates were taken."))
            return redirect(b.listing.get_absolute_url())
        b.hold_expires_at = timezone.now() + timedelta(minutes=StaySetting.load().hold_minutes)
        b.save(update_fields=["hold_expires_at"])
    if request.method == "POST":
        if not request.POST.get("agree"):
            messages.error(request, _("Please accept the house rules and cancellation policy."))
        else:
            try:
                return redirect(pay.start_gateway(request, b.payment))
            except GatewayError as e:
                messages.error(request, str(e))
    return render(request, "stays/checkout.html", {"b": b, "s": b.listing, "policy": POLICY_TEXT[b.cancellation_policy]})


def _booking_for(request, pk):
    b = get_object_or_404(Booking.objects.select_related("listing__property__sector", "listing__host__user",
                                                        "guest__user", "payment"), pk=pk)
    p = request.profile
    is_host = b.listing.host_id == p.pk or (b.listing.co_host_id == p.pk)
    if b.guest_id != p.pk and not is_host:
        raise Http404
    return b, is_host


@profile_required()
def booking(request, pk):
    b, is_host = _booking_for(request, pk)
    me = request.profile
    guest_form = GuestForm(request.POST if request.POST.get("form") == "guest" else None, prefix="g")
    if request.method == "POST":
        act = request.POST.get("form")
        try:
            if act == "guest" and guest_form.is_valid() and b.status in ("confirmed", "requested", "checked_in"):
                g = guest_form.save(commit=False)
                g.booking = b
                g.save()
                messages.success(request, _("Guest added."))
            elif act == "remove_guest":
                BookingGuest.objects.filter(pk=request.POST.get("guest"), booking=b).delete()
            elif act == "answer" and is_host:
                services.host_answer(b, request.POST.get("decision") == "accept")
            elif act == "cancel" and not is_host:
                refund = services.cancel_by_guest(b, request.POST.get("reason", ""))
                messages.info(request, _("Cancelled. Refund: BDT %(r)s") % {"r": refund})
            elif act == "cancel" and is_host:
                if not request.POST.get("reason"):
                    raise StayError(_("Give the guest a reason."))
                services.cancel_by_host(b, request.POST["reason"])
                messages.info(request, _("Cancelled. The guest is refunded in full and a penalty is recorded."))
            elif act == "issue":
                StayIssue.objects.create(booking=b, reported_by=me, text=request.POST.get("text", "")[:2000],
                                         urgent=bool(request.POST.get("urgent")))
                other = b.guest if is_host else b.listing.host
                notify(other, "Problem reported on a stay", f"{b.code}: {request.POST.get('text', '')[:300]}",
                       reverse("stays:booking", args=[b.pk]))
                messages.success(request, _("Reported. The other side and our support team have been told."))
            elif act == "claim" and is_host:
                form = ClaimForm(request.POST, request.FILES)
                limit = b.check_out + timedelta(days=StaySetting.load().deposit_claim_days)
                if b.deposit_status != "held" or timezone.localdate() > limit or b.status != "completed":
                    raise StayError(_("A damage claim is possible only within the set days after check-out."))
                if form.is_valid():
                    content, _h = clean_image(form.cleaned_data["photo"])
                    b.deposit_claim_photo.save("c.jpg", content, save=False)
                    b.deposit_claim = min(form.cleaned_data["amount"], b.deposit)
                    b.deposit_claim_reason = form.cleaned_data["reason"]
                    b.deposit_status = "claimed"
                    b.save()
                    notify(b.guest, "Damage claim on your deposit", f"The host claimed BDT {b.deposit_claim} for {b.code}. "
                           "Our team will decide.", reverse("stays:booking", args=[b.pk]))
                    messages.success(request, _("Claim sent to our team."))
            elif act == "review":
                about_host = not is_host
                if b.status != "completed" or b.reviews.filter(author=me).exists():
                    raise StayError(_("You can review once, after the stay."))
                rf = ReviewForm(request.POST, about_host=about_host)
                if rf.is_valid():
                    r = rf.save(commit=False)
                    r.booking, r.author, r.about_host = b, me, about_host
                    r.save()
                    services.publish_reviews()
                    messages.success(request, _("Thank you for your review."))
        except StayError as e:
            messages.error(request, str(e))
        return redirect("stays:booking", pk=pk)
    refund_preview = None
    if not is_host and b.status == "confirmed":
        rs, kept, pct = services.refund_for_guest_cancel(b)
        refund_preview = {"stay": rs, "deposit": b.deposit, "total": rs + b.deposit, "pct": pct}
    show_address = b.status in ("confirmed", "checked_in", "completed")
    can_claim = is_host and b.status == "completed" and b.deposit_status == "held" and \
        timezone.localdate() <= b.check_out + timedelta(days=StaySetting.load().deposit_claim_days)
    return render(request, "stays/booking.html", {
        "b": b, "s": b.listing, "is_host": is_host, "guest_form": guest_form, "refund_preview": refund_preview,
        "show_address": show_address, "can_claim": can_claim, "claim_form": ClaimForm(),
        "review_form": ReviewForm(about_host=not is_host) if b.status == "completed" and not b.reviews.filter(author=me).exists() else None,
        "reviews": b.reviews.filter(published=True, hidden=False), "other": b.guest if is_host else b.listing.host,
        "policy": POLICY_TEXT[b.cancellation_policy], "guests_missing": b.guests_missing if hasattr(b, "guests_missing") else None})


@profile_required()
def change_dates(request, pk):
    b, is_host = _booking_for(request, pk)
    if is_host:
        raise Http404
    q = diff = None
    ci, co, guests = parse_date(request.POST.get("check_in") or request.GET.get("check_in") or ""), \
        parse_date(request.POST.get("check_out") or request.GET.get("check_out") or ""), \
        int(request.POST.get("guests") or request.GET.get("guests") or b.guests)
    if ci and co:
        try:
            q, diff = services.change_quote(b, ci, co, guests)
        except StayError as e:
            messages.error(request, str(e))
    if request.method == "POST" and q is not None:
        if diff > 0:
            p = pay.create_payment(profile=request.profile, purpose=Payment.Purpose.OTHER, amount=diff, target=b,
                                   description=f"Date change for {b.code}")
            p.gateway_data = {"change": {"in": ci.isoformat(), "out": co.isoformat(), "guests": guests}}
            p.save(update_fields=["gateway_data"])
            return redirect(pay.start_gateway(request, p))
        services.apply_change(b, ci, co, guests, q)
        if diff < 0:
            pay.issue_refund(b.payment, -diff, f"Date change for {b.code}")
            b.total_paid += diff
            b.save(update_fields=["total_paid"])
        notify(b.listing.host, "Stay dates changed", f"{b.code} is now {ci:%d %b} to {co:%d %b}.",
               reverse("stays:booking", args=[b.pk]))
        messages.success(request, _("Dates changed."))
        return redirect("stays:booking", pk=pk)
    return render(request, "stays/change.html", {"b": b, "q": q, "diff": diff, "ci": ci, "co": co, "guests": guests})


@profile_required()
def my_bookings(request):
    qs = request.profile.stay_bookings.select_related("listing__property__sector").exclude(status="expired")
    today = timezone.localdate()
    upcoming = [b for b in qs if b.check_out >= today and b.status in ("held", "requested", "confirmed", "checked_in")]
    past = [b for b in qs if b not in upcoming]
    return render(request, "stays/my_bookings.html", {"upcoming": upcoming, "past": past})


# ------------------------------------------------------------------ hosts


def _host_props(profile):
    return profile.properties.filter(kind__in=["flat", "building"], completion__in=["complete", "semi"])\
        .exclude(status__in=["sold", "rejected"])


@profile_required("owner")
def host_dashboard(request):
    me = request.profile
    listings = me.stay_listings.select_related("property__sector").prefetch_related("photos")
    today = timezone.localdate()
    bk = Booking.objects.filter(listing__host=me).select_related("listing", "guest__user")
    arrivals = bk.filter(check_in=today, status__in=["confirmed", "checked_in"])
    departures = bk.filter(check_out=today, status__in=["checked_in", "confirmed"])
    requests_ = bk.filter(status="requested")
    upcoming = bk.filter(status="confirmed", check_in__gt=today).order_by("check_in")[:10]
    gross, penalties = services.host_balance(me)
    month_start = today.replace(day=1)
    month_end = (month_start + timedelta(days=32)).replace(day=1)
    nights_taken = 0
    nights_total = 0
    for s in listings.filter(status="active"):
        nights_total += s.units * (month_end - month_start).days
        for b in bk.filter(listing=s, status__in=["confirmed", "checked_in", "completed"], check_in__lt=month_end,
                           check_out__gt=month_start):
            nights_taken += (min(b.check_out, month_end) - max(b.check_in, month_start)).days
    earned_month = sum((b.host_share for b in bk.filter(status__in=["confirmed", "checked_in", "completed"],
                                                        check_in__gte=month_start, check_in__lt=month_end)), Decimal("0"))
    return render(request, "stays/host_dashboard.html", {
        "listings": listings, "arrivals": arrivals, "departures": departures, "requests": requests_,
        "upcoming": upcoming, "balance": gross - penalties, "penalties": penalties,
        "occupancy": round(100 * nights_taken / nights_total) if nights_total else 0, "earned_month": earned_month,
        "account": getattr(me, "payout_account", None), "can_list": _host_props(me).exists(),
        "payouts": me.payouts.all()[:5]})


@profile_required("owner")
def listing_form(request, pk=None):
    me = request.profile
    s = get_object_or_404(StayListing, pk=pk, host=me) if pk else None
    props = _host_props(me)
    if not props.exists():
        messages.info(request, _("First post a complete or semi-complete flat or building under My properties."))
        return redirect("listings:create")
    initial = {}
    if not s:
        p = props.filter(kind="flat").first() or props.first()
        initial = {"property": p, "title": p.title, "bedrooms": p.bedrooms or 2, "bathrooms": p.bathrooms or 2,
                   "description": p.description}
    form = StayListingForm(request.POST or None, instance=s, properties=props, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.host = me
        if obj.pk and obj.status == "active":
            pass
        obj.save()
        form.save_m2m()
        messages.success(request, _("Saved. Add photos, then send it for approval."))
        return redirect("stays:host_photos", pk=obj.pk)
    return render(request, "stays/listing_form.html", {"form": form, "s": s})


@profile_required("owner")
def host_photos(request, pk):
    s = get_object_or_404(StayListing, pk=pk, host=request.profile)
    if request.method == "POST":
        if request.POST.get("delete"):
            StayPhoto.objects.filter(pk=request.POST["delete"], listing=s).delete()
        else:
            n = 0
            for f in request.FILES.getlist("photos")[:30]:
                content, _h = clean_image(f)
                ph = StayPhoto(listing=s, order=s.photos.count())
                ph.image.save("s.jpg", content, save=True)
                n += 1
            messages.success(request, _("%(n)s photo(s) added.") % {"n": n})
        return redirect("stays:host_photos", pk=pk)
    return render(request, "stays/host_photos.html", {"s": s})


@profile_required("owner")
@require_POST
def host_action(request, pk):
    s = get_object_or_404(StayListing, pk=pk, host=request.profile)
    act = request.POST.get("action")
    if act == "submit":
        if not s.property.sector.stays_enabled:
            messages.error(request, _("Short stays are not allowed in %(s)s yet. The Authority decides which sectors.") % {"s": s.sector})
        elif not (s.photos.exists() or s.property.photos.exists()):
            messages.error(request, _("Add photos first."))
        elif not request.profile.is_paid_active:
            return redirect("payments:pay_registration")
        else:
            s.status = "in_review"
            s.save()
            messages.success(request, _("Sent for approval."))
    elif act == "pause" and s.status == "active":
        s.status = "paused"
        s.save()
    elif act == "resume" and s.status == "paused":
        s.status = "active"
        s.save()
    return redirect("stays:host_dashboard")


@profile_required("owner")
def host_calendar(request, pk):
    s = get_object_or_404(StayListing, pk=pk, host=request.profile)
    bform = BlockForm(request.POST if request.POST.get("form") == "block" else None, prefix="b")
    sform = SeasonForm(request.POST if request.POST.get("form") == "season" else None, prefix="s")
    if request.method == "POST":
        f = request.POST.get("form")
        if f == "block" and bform.is_valid():
            blk = bform.save(commit=False)
            blk.listing = s
            blk.save()
        elif f == "season" and sform.is_valid():
            se = sform.save(commit=False)
            se.listing = s
            se.save()
        elif f == "unblock":
            s.blocks.filter(pk=request.POST.get("pk")).exclude(source="penalty").delete()
        elif f == "unseason":
            s.seasons.filter(pk=request.POST.get("pk")).delete()
        elif f == "ical" and request.FILES.get("ics"):
            n = services.ical_import(s, request.FILES["ics"].read().decode("utf-8", "ignore"))
            messages.success(request, _("%(n)s booking(s) imported from the other calendar.") % {"n": n})
        return redirect("stays:host_calendar", pk=pk)
    today = timezone.localdate()
    months = []
    d = today.replace(day=1)
    for _i in range(3):
        months.append((d, services.month_grid(s, d.year, d.month)))
        d = (d + timedelta(days=32)).replace(day=1)
    export = request.build_absolute_uri(reverse("stays:ical", args=[s.pk, s.ical_token]))
    return render(request, "stays/host_calendar.html", {"s": s, "bform": bform, "sform": sform, "months": months,
                                                        "export": export})


def ical(request, pk, token):
    s = get_object_or_404(StayListing, pk=pk, ical_token=token)
    return HttpResponse(services.ical_export(s), content_type="text/calendar; charset=utf-8")


@profile_required("owner")
def payout_account(request):
    acc = getattr(request.profile, "payout_account", None)
    form = PayoutAccountForm(request.POST or None, instance=acc)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.profile = request.profile
        if form.changed_data:
            obj.changed_at = timezone.now()
            obj.name_checked = obj.account_name.strip().lower() == request.user.full_name.strip().lower()
        obj.save()
        hours = StaySetting.load().payout_cooling_hours
        messages.success(request, _("Saved. For your safety, payouts to a new account start after %(h)s hours.") % {"h": hours})
        return redirect("stays:host_dashboard")
    return render(request, "stays/payout_account.html", {"form": form, "acc": acc})


@profile_required("owner")
def earnings(request):
    me = request.profile
    bk = Booking.objects.filter(listing__host=me).exclude(status__in=["held", "expired", "declined"])\
        .select_related("listing", "payout").order_by("-check_in")
    return render(request, "stays/earnings.html", {"bookings": bk[:200], "payouts": me.payouts.all()})


# ------------------------------------------------------------------ staff


@staff_required("stays.review_stay")
def staff_review(request):
    if request.method == "POST":
        s = get_object_or_404(StayListing, pk=request.POST.get("listing"))
        if request.POST.get("decision") == "approve":
            s.status, s.review_note = "active", ""
            notify(s.host, "Your stay is listed", f'"{s.title}" is now open for bookings.', s.get_absolute_url())
        else:
            s.status, s.review_note = "rejected", request.POST.get("note", "")[:255]
            notify(s.host, "Stay listing needs changes", s.review_note)
        s.save()
        return redirect("stays:staff_review")
    items = StayListing.objects.filter(status="in_review").select_related("host", "property__sector")
    return render(request, "stays/staff_review.html", {"items": items})


@staff_required("stays.manage_payouts")
def staff_payouts(request):
    if request.method == "POST":
        act = request.POST.get("action")
        try:
            if act == "check_name":
                acc = get_object_or_404(PayoutAccount, pk=request.POST.get("account"))
                acc.name_checked = True
                acc.save(update_fields=["name_checked"])
            elif act == "prepare":
                host = get_object_or_404(Profile, pk=request.POST.get("host"))
                services.prepare_payout(host, request.user)
                messages.success(request, _("Payout prepared. A second person must approve it."))
            elif act == "approve":
                if not request.user.has_perm("stays.approve_payouts"):
                    raise StayError(_("You cannot approve payouts."))
                services.approve_payout(get_object_or_404(Payout, pk=request.POST.get("payout")), request.user)
            elif act == "paid":
                services.mark_paid(get_object_or_404(Payout, pk=request.POST.get("payout")), request.POST.get("reference", ""))
            elif act == "settle_claim":
                b = get_object_or_404(Booking, pk=request.POST.get("booking"), deposit_status="claimed")
                services.settle_claim(b, Decimal(request.POST.get("to_host") or "0"), request.user)
        except (StayError, ValueError) as e:
            messages.error(request, str(e))
        return redirect("stays:staff_payouts")
    hosts = Profile.objects.filter(stay_listings__isnull=False).distinct().select_related("user")
    rows = []
    for h in hosts:
        gross, pen = services.host_balance(h)
        if gross:
            rows.append({"host": h, "gross": gross, "penalties": pen, "net": gross - pen,
                         "acc": getattr(h, "payout_account", None)})
    return render(request, "stays/staff_payouts.html", {
        "rows": rows, "pending": Payout.objects.filter(status__in=["pending", "approved"]).select_related("host", "prepared_by"),
        "paid": Payout.objects.filter(status="paid")[:20],
        "claims": Booking.objects.filter(deposit_status="claimed").select_related("listing", "guest__user")})


@staff_required("stays.view_guest_register")
def guest_register(request):
    """Who is staying where, for gate security (SRS STY-13)."""
    day = parse_date(request.GET.get("date") or "") or timezone.localdate()
    bk = Booking.objects.filter(status__in=["confirmed", "checked_in"], check_in__lte=day, check_out__gt=day)\
        .select_related("listing__property__sector", "guest__user").prefetch_related("guest_list")
    if request.GET.get("format") == "csv":
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="guest-register-{day}.csv"'
        w = csv.writer(resp)
        w.writerow(["Booking", "Sector", "Road", "Plot", "Check-in", "Check-out", "Guest", "ID type", "ID number",
                    "Nationality", "Visa", "Phone"])
        for b in bk:
            p = b.listing.property
            rows = list(b.guest_list.all()) or [None]
            for g in rows:
                w.writerow([b.code, p.sector, p.road, p.plot_no, b.check_in, b.check_out,
                            g.full_name if g else b.guest.user.full_name, g.get_id_type_display() if g else "",
                            g.id_number if g else "", g.nationality if g else "", g.visa_number if g else "",
                            g.phone if g else b.guest.user.mobile])
        from verification.models import DocumentAccessLog
        DocumentAccessLog.objects.create(user=request.user, file_name=f"guest-register-{day}", object_label="Guest register export",
                                         reason="export", ip=request.META.get("REMOTE_ADDR"))
        return resp
    return render(request, "stays/guest_register.html", {"bookings": bk, "day": day})
