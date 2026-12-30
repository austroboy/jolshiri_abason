from datetime import timedelta

from django.contrib import messages
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.decorators import profile_required
from accounts.models import Profile
from core.images import clean_image
from core.models import Sector
from core.notify import notify
from payments import services as pay
from payments.sslcommerz import GatewayError

from . import logic
from .forms import (ContractForm, OfferingForm, ProviderInfoForm, QuoteForm, RequestForm, ReviewForm, StaffNeedForm,
                    StaffOfferForm, TechnicianForm)
from .logic import ServiceError
from .models import (Invite, MaintenanceContract, ProviderInfo, Quotation, RequestPhoto, ServiceCategory,
                     ServiceOffering, ServiceRequest, ServiceReview, StaffNeed, StaffOffer, Technician)


# ------------------------------------------------------------------ directory


def directory(request):
    from django.core.paginator import Paginator
    from django.db.models import Count

    from . import catalog
    g = request.GET
    cat, sector, group, q = g.get("category", ""), g.get("sector", ""), g.get("group", ""), g.get("q", "").strip()
    ptype = g.get("type", "")
    live = Profile.objects.filter(kind="service", status="active", is_verified=True)
    qs = live.select_related("provider_info").prefetch_related("offerings__category")
    cats = list(ServiceCategory.objects.filter(is_active=True))
    current = next((c for c in cats if str(c.pk) == cat), None)
    if current:
        group = current.group
        qs = qs.filter(offerings__category=current, offerings__is_active=True)
    elif group in catalog.GROUPS:
        qs = qs.filter(offerings__category__group=group, offerings__is_active=True)
    else:
        group = ""
    if q:
        words = q.lower()
        hit = [c.pk for c in cats if words in c.name.lower() or words in (c.name_bn or "")
               or any(w and w in (c.keywords or "").lower().split() for w in words.split())]
        qs = qs.filter(Q(offerings__category__in=hit) | Q(offerings__title__icontains=q) | Q(company_name__icontains=q)
                       | Q(display_name__icontains=q) | Q(bio__icontains=q) | Q(provider_info__qualification__icontains=q))
    if sector and sector.isdigit():
        qs = qs.filter(Q(provider_info__sectors=sector) | Q(provider_info__sectors__isnull=True))
    if ptype in ("shop", "company", "individual"):
        qs = qs.filter(provider_info__provider_type=ptype)
    if g.get("female"):
        qs = qs.filter(provider_info__gender="female")
    if g.get("emergency"):
        qs = qs.filter(provider_info__emergency=True)
    qs = qs.distinct().order_by("-provider_info__rating", "-provider_info__jobs_done", "pk")
    page = Paginator(qs, 24).get_page(g.get("page"))
    logic.decorate(page, current)
    counts = dict(ServiceOffering.objects.filter(is_active=True, provider__in=live).values("category__group")
                  .annotate(n=Count("provider", distinct=True)).values_list("category__group", "n"))
    by_group = {}
    for c in cats:
        by_group.setdefault(c.group, []).append(c)
    groups = [{**catalog.meta(code), "cats": by_group.get(code, []), "count": counts.get(code, 0)}
              for code in catalog.GROUPS if by_group.get(code)]
    chosen = next((x for x in groups if x["code"] == group), None)
    keep = {k: v for k, v in g.items() if k != "page" and v}
    from urllib.parse import urlencode
    popular = [_("Math tutor"), _("Quran teacher"), _("Bua"), _("Darwan"), _("AC repair"), _("Nurse"), _("Driver")]
    return render(request, "services/directory.html", {"popular": popular,
        "page": page, "shops": page.object_list, "groups": groups, "chosen": chosen, "current": current, "cat": cat,
        "sector": sector, "q": q, "ptype": ptype, "sectors": Sector.objects.filter(is_active=True),
        "total": live.count(), "query": urlencode(keep), "filtered": bool(keep),
        "staff_count": StaffOffer.objects.filter(is_active=True, provider__in=live).count(),
        "need_count": StaffNeed.objects.filter(status="open", expires_on__gte=timezone.localdate()).count()})


def shop(request, pk):
    p = get_object_or_404(Profile.objects.select_related("provider_info", "user"), pk=pk, kind="service")
    logic.decorate([p])
    return render(request, "services/shop.html", {
        "tone": p.tone, "cats": p.cats,
        "staff": p.staff_offers.filter(is_active=True).select_related("category", "provider__provider_info"),
        "p": p, "info": getattr(p, "provider_info", None), "offers": p.offerings.filter(is_active=True).select_related("category"),
        "reviews": ServiceReview.objects.filter(provider=p, hidden=False).select_related("author")[:20],
        "techs": p.technicians.filter(is_active=True).count()})


# ------------------------------------------------------------------ owners


@profile_required("owner", "visitor")
def my_requests(request):
    reqs = request.profile.service_requests.select_related("category", "chosen").prefetch_related("quotes")
    contracts = request.profile.maintenance_contracts.select_related("provider", "category")
    return render(request, "services/my_requests.html", {"reqs": reqs, "contracts": contracts})


@profile_required("owner", "visitor")
def new_request(request):
    owner = request.profile
    initial = {"preferred_date": timezone.localdate() + timedelta(days=1)}
    if request.GET.get("category"):
        initial["category"] = request.GET["category"]
    prop = owner.properties.exclude(status="sold").first()
    if prop:
        initial.update(property=prop, sector=prop.sector, address=f"Road {prop.road}, Plot {prop.plot_no}")
    shop_pk = request.GET.get("shop")
    if request.GET.get("preview"):
        for k in ("category", "property", "sector", "address", "title", "description", "preferred_date", "preferred_slot"):
            if request.GET.get(k):
                initial[k] = request.GET[k]
        initial["emergency"] = bool(request.GET.get("emergency"))
    if shop_pk and not request.GET.get("category"):
        first = ServiceOffering.objects.filter(provider_id=shop_pk, is_active=True).first()
        if first:
            initial["category"] = first.category_id
    form = RequestForm(request.POST or None, owner=owner, initial=initial)
    if request.method == "POST" and form.is_valid():
        if not owner.is_paid_active:
            messages.warning(request, _("Your registration must be active to request a service."))
            return redirect("payments:pay_registration")
        req = form.save(commit=False)
        req.owner = owner
        req.save()
        for f in request.FILES.getlist("photos")[:6]:
            content, _h = clean_image(f)
            ph = RequestPhoto(request=req)
            ph.image.save("r.jpg", content, save=True)
        ids = [int(i) for i in request.POST.getlist("shops") if i.isdigit()]
        try:
            payment = logic.submit(req, ids)
        except ServiceError as e:
            messages.error(request, str(e))
            req.delete()
            return render(request, "services/new_request.html", {"form": form, "shops": [], "chosen_shop": shop_pk})
        if payment is None:
            return redirect("services:request", pk=req.pk)
        try:
            return redirect(pay.start_gateway(request, payment))
        except GatewayError as e:
            messages.error(request, str(e))
            return redirect("services:request", pk=req.pk)
    shops = []
    cat_id = form["category"].value()
    sec_id = form["sector"].value()
    if cat_id and sec_id:
        try:
            shops = logic.matching_providers(ServiceCategory.objects.get(pk=cat_id), Sector.objects.get(pk=sec_id),
                                             bool(form["emergency"].value()))[:10]
        except (ServiceCategory.DoesNotExist, Sector.DoesNotExist, ValueError):
            shops = []
    cats = ServiceCategory.objects.filter(is_active=True)
    return render(request, "services/new_request.html", {"form": form, "shops": shops, "chosen_shop": shop_pk,
                                                         "fees": {str(c.pk): [f"{c.request_fee:.0f}", f"{c.emergency_fee:.0f}"] for c in cats}})


def _req_for(request, pk):
    req = get_object_or_404(ServiceRequest.objects.select_related("category", "sector", "owner__user", "chosen",
                                                                  "technician", "accepted_quote"), pk=pk)
    me = request.profile
    if req.owner_id == me.pk:
        return req, "owner", None
    inv = req.invites.filter(provider=me).first()
    if inv and req.status != "draft":
        return req, "shop", inv
    raise Http404


@profile_required("owner", "visitor", "service")
def request_detail(request, pk):
    req, role, inv = _req_for(request, pk)
    me = request.profile
    qform = None
    if role == "shop":
        mine = req.quotes.filter(provider=me).first()
        qform = QuoteForm(request.POST if request.POST.get("form") == "quote" else None, instance=mine)
    if request.method == "POST":
        act = request.POST.get("form")
        try:
            if role == "owner":
                if act == "accept":
                    logic.accept(req, get_object_or_404(Quotation, pk=request.POST.get("quote"), request=req))
                    messages.success(request, _("Shop chosen. Give them your code %(c)s when the job is done.") % {"c": req.completion_code})
                elif act == "confirm":
                    logic.confirm(req)
                    messages.success(request, _("Thank you. Please rate the shop."))
                elif act == "cancel":
                    refund = logic.cancel(req, request.POST.get("reason", "")[:255] or "Cancelled by owner")
                    messages.info(request, _("Cancelled.") + (f" {_('Fee refunded')}: BDT {refund}" if refund else ""))
                elif act == "revisit":
                    child = logic.revisit(req, request.POST.get("text", "")[:500])
                    return redirect("services:request", pk=child.pk)
                elif act == "review":
                    rf = ReviewForm(request.POST)
                    if rf.is_valid():
                        logic.save_review(req, me, rf)
                        messages.success(request, _("Thank you for your review."))
                elif act == "pay":
                    return redirect(pay.start_gateway(request, req.payment))
            else:
                if act == "quote" and qform.is_valid():
                    logic.quote(req, me, qform)
                    messages.success(request, _("Quotation sent."))
                elif act == "decline":
                    logic.decline(req, me)
                    messages.info(request, _("Declined."))
                elif act == "advance":
                    tech = me.technicians.filter(pk=request.POST.get("technician")).first() if request.POST.get("technician") else None
                    logic.advance(req, me, request.POST.get("status"), request.POST.get("code", ""), tech,
                                  request.POST.get("note", "")[:255])
                elif act == "reply" and hasattr(req, "review") and not req.review.reply:
                    req.review.reply = request.POST.get("reply", "")[:1000]
                    req.review.save(update_fields=["reply"])
        except (ServiceError, GatewayError) as e:
            messages.error(request, str(e))
        return redirect("services:request", pk=pk)
    quotes = req.quotes.select_related("provider__provider_info") if role == "owner" else req.quotes.filter(provider=me)
    return render(request, "services/request.html", {
        "req": req, "role": role, "inv": inv, "qform": qform, "quotes": quotes,
        "invites": req.invites.select_related("provider") if role == "owner" else [],
        "events": req.events.select_related("by"), "photos": req.photos.all(),
        "techs": me.technicians.filter(is_active=True) if role == "shop" else [],
        "review_form": ReviewForm() if role == "owner" and req.status == "confirmed" and not hasattr(req, "review") else None,
        "show_address": role == "owner" or (req.chosen_id == me.pk),
        "flow": [("accepted", _("Shop chosen")), ("on_the_way", _("On the way")), ("in_progress", _("Working")),
                 ("done", _("Done")), ("confirmed", _("Confirmed"))]})


@profile_required("owner")
def contracts(request):
    form = ContractForm(request.POST or None, owner=request.profile)
    shop_pk = request.POST.get("provider") or request.GET.get("shop")
    shop_obj = Profile.objects.filter(pk=shop_pk, kind="service").first() if shop_pk else None
    if request.method == "POST" and form.is_valid() and shop_obj:
        c = form.save(commit=False)
        c.owner, c.provider, c.next_visit = request.profile, shop_obj, c.start
        c.save()
        notify(shop_obj, "Maintenance contract proposed", f"{request.user.full_name} proposes a yearly {c.category.name} "
               f"contract for BDT {c.yearly_price}.", reverse("services:provider_contracts"))
        messages.success(request, _("Proposal sent to the shop."))
        return redirect("services:my_requests")
    return render(request, "services/contract_form.html", {"form": form, "shop": shop_obj})


# ------------------------------------------------------------------ shops


@profile_required("service")
def provider_requests(request):
    me = request.profile
    tab = request.GET.get("tab", "new")
    inv = Invite.objects.filter(provider=me).exclude(request__status="draft").select_related("request__category", "request__sector")
    if tab == "new":
        inv = inv.filter(status="sent", request__status__in=["open", "quoted"])
    elif tab == "quoted":
        inv = inv.filter(status="quoted", request__status__in=["open", "quoted"])
    elif tab == "jobs":
        inv = inv.filter(status="won").exclude(request__status__in=["confirmed", "cancelled"])
    else:
        inv = inv.filter(Q(status__in=["lost", "declined"]) | Q(request__status__in=["confirmed", "cancelled", "expired"]))
    counts = {t: 0 for t in ("new", "quoted", "jobs")}
    base = Invite.objects.filter(provider=me).exclude(request__status="draft")
    counts["new"] = base.filter(status="sent", request__status__in=["open", "quoted"]).count()
    counts["quoted"] = base.filter(status="quoted", request__status__in=["open", "quoted"]).count()
    counts["jobs"] = base.filter(status="won").exclude(request__status__in=["confirmed", "cancelled"]).count()
    return render(request, "services/provider_requests.html", {"invites": inv[:100], "tab": tab, "counts": counts})


@profile_required("service")
def my_services(request):
    me = request.profile
    info, _c = ProviderInfo.objects.get_or_create(profile=me)
    f = request.POST.get("form")
    iform = ProviderInfoForm(request.POST if f == "info" else None, request.FILES if f == "info" else None, instance=info, prefix="i")
    oform = OfferingForm(request.POST if f == "offer" else None, prefix="o")
    tform = TechnicianForm(request.POST if f == "tech" else None, request.FILES if f == "tech" else None, prefix="t")
    if request.method == "POST":
        if f == "info" and iform.is_valid():
            iform.save()
        elif f == "offer" and oform.is_valid():
            o = oform.save(commit=False)
            o.provider = me
            o.save()
        elif f == "tech" and tform.is_valid():
            t = tform.save(commit=False)
            t.provider = me
            t.save()
        elif f == "toggle_offer":
            o = get_object_or_404(ServiceOffering, pk=request.POST.get("pk"), provider=me)
            o.is_active = not o.is_active
            o.save(update_fields=["is_active"])
        elif f == "toggle_tech":
            t = get_object_or_404(Technician, pk=request.POST.get("pk"), provider=me)
            t.is_active = not t.is_active
            t.save(update_fields=["is_active"])
        else:
            return render(request, "services/my_services.html", {"iform": iform, "oform": oform, "tform": tform,
                                                                 "offers": me.offerings.select_related("category"),
                                                                 "techs": me.technicians.all()})
        messages.success(request, _("Saved."))
        return redirect("services:my_services")
    return render(request, "services/my_services.html", {"iform": iform, "oform": oform, "tform": tform,
                                                         "offers": me.offerings.select_related("category"),
                                                         "techs": me.technicians.all()})


@profile_required("service")
def jobs(request):
    me = request.profile
    qs = ServiceRequest.objects.filter(chosen=me).exclude(status__in=["cancelled"]).select_related("category", "sector",
                                                                                                    "technician")
    today = timezone.localdate()
    days = []
    for i in range(14):
        d = today + timedelta(days=i)
        days.append((d, [r for r in qs if r.preferred_date == d and r.status not in ("confirmed",)]))
    overdue = [r for r in qs if r.preferred_date < today and r.status in ("accepted", "on_the_way", "in_progress")]
    return render(request, "services/jobs.html", {"days": days, "overdue": overdue,
                                                  "done": qs.filter(status="confirmed")[:20]})


@profile_required("service")
def provider_contracts(request):
    me = request.profile
    if request.method == "POST":
        c = get_object_or_404(MaintenanceContract, pk=request.POST.get("contract"), provider=me, status="proposed")
        c.status = "active" if request.POST.get("decision") == "accept" else "declined"
        c.save(update_fields=["status"])
        notify(c.owner, "Maintenance contract " + c.status, f"{me.company_name or me.display_name} {c.status} your proposal.")
        return redirect("services:provider_contracts")
    return render(request, "services/provider_contracts.html", {
        "contracts": me.provider_contracts.select_related("owner", "category", "property")})


# ------------------------------------------------------------------ staff supply board (darwan, bua, driver ...)


def _can_post(request):
    from listings.services import can_see_full
    return request.user.is_authenticated and request.profile is not None and can_see_full(request)


def staff_board(request):
    from . import catalog
    tab = "needs" if request.GET.get("tab") == "needs" else "offers"
    cats = ServiceCategory.objects.filter(is_active=True, staffing=True)
    cat = request.GET.get("category", "")
    live = Profile.objects.filter(kind="service", status="active", is_verified=True)
    offers = StaffOffer.objects.filter(is_active=True, provider__in=live)\
        .select_related("category", "provider__provider_info").prefetch_related("sectors")
    needs = StaffNeed.objects.filter(status="open", expires_on__gte=timezone.localdate())\
        .select_related("category", "sector", "author")
    if cat.isdigit():
        offers, needs = offers.filter(category_id=cat), needs.filter(category_id=cat)
    me = request.profile if request.user.is_authenticated else None
    return render(request, "services/staff_board.html", {
        "tab": tab, "cats": cats, "cat": cat, "offers": offers[:60], "needs": needs[:60],
        "n_offers": offers.count(), "n_needs": needs.count(), "tone": catalog.meta("security"),
        "my_offers": StaffOffer.objects.filter(provider=me).select_related("category") if me and me.kind == "service" else [],
        "my_needs": StaffNeed.objects.filter(author=me).select_related("category") if me and me.kind != "service" else []})


@profile_required("service")
def staff_offer_new(request, pk=None):
    offer = get_object_or_404(StaffOffer, pk=pk, provider=request.profile) if pk else None
    form = StaffOfferForm(request.POST or None, instance=offer,
                          initial={"category": request.GET.get("category")} if not offer else None)
    if request.method == "POST" and form.is_valid():
        o = form.save(commit=False)
        o.provider = request.profile
        o.save()
        form.save_m2m()
        messages.success(request, _("Your staff post is live. Residents who need people can message you."))
        return redirect(o.get_absolute_url())
    return render(request, "services/staff_form.html", {"form": form, "mode": "offer", "obj": offer})


@profile_required()
def staff_need_new(request):
    if request.profile.kind == "service":
        return redirect("services:staff_offer_new")
    if not _can_post(request):
        messages.info(request, _("Posting a need needs an active registration."))
        return redirect(reverse("services:staff_board") + "?tab=needs")
    form = StaffNeedForm(request.POST or None, initial={"category": request.GET.get("category")})
    if request.method == "POST" and form.is_valid():
        n = form.save(commit=False)
        n.author = request.profile
        n.expires_on = timezone.localdate() + timedelta(days=45)
        n.save()
        messages.success(request, _("Your need is posted. Agencies with staff can message you."))
        return redirect(n.get_absolute_url())
    return render(request, "services/staff_form.html", {"form": form, "mode": "need"})


def staff_offer(request, pk):
    o = get_object_or_404(StaffOffer.objects.select_related("category", "provider__provider_info"), pk=pk)
    mine = request.user.is_authenticated and o.provider.user_id == request.user.id
    if not o.is_active and not mine:
        raise Http404
    if request.method == "POST" and mine:
        o.is_active = not o.is_active
        o.save(update_fields=["is_active"])
        return redirect(o.get_absolute_url())
    return render(request, "services/staff_offer.html", {"o": o, "mine": mine, "can_contact": not mine and _can_post(request),
                                                         "tone": o.category.meta})


def staff_need(request, pk):
    n = get_object_or_404(StaffNeed.objects.select_related("category", "sector", "author"), pk=pk)
    mine = request.user.is_authenticated and n.author.user_id == request.user.id
    if n.status != "open" and not mine:
        raise Http404
    if request.method == "POST" and mine:
        n.status = "filled" if request.POST.get("filled") else "closed"
        n.save(update_fields=["status"])
        messages.success(request, _("Closed. Thank you."))
        return redirect(n.get_absolute_url())
    agencies = StaffOffer.objects.filter(category=n.category, is_active=True, provider__status="active")\
        .select_related("provider__provider_info")[:6]
    return render(request, "services/staff_need.html", {
        "n": n, "mine": mine, "agencies": agencies, "tone": n.category.meta,
        "can_contact": not mine and _can_post(request) and request.profile.kind == "service"})
