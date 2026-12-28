from django.contrib import messages
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.decorators import profile_required
from accounts.models import Profile
from core.notify import notify
from core.staff import staff_required
from listings.models import Property
from verification.services import serve_private

from . import services
from .forms import (BidForm, DeveloperInfoForm, MilestoneForm, OfflinePaymentForm, PortfolioForm, ProgressForm,
                    QuestionForm, TenderForm, VariationForm, VisitForm)
from .models import (Bid, DeveloperInfo, Milestone, OffPlatformPayment, PortfolioProject, Project, SiteVisit, Tender,
                     TenderQuestion, Variation)
from .services import BidError

# ------------------------------------------------------------------ owner: tenders


@profile_required("owner")
def my_tenders(request, kind="development"):
    tenders = request.profile.tenders.filter(kind=kind).select_related("property__sector")\
        .annotate(n_bids=Count("bids", filter=~Q(bids__status="withdrawn")))
    for t in tenders:
        t.refresh_state()
    return render(request, "bidding/my_tenders.html", {"tenders": tenders, "kind": kind,
                                                       "kind_label": Tender.Kind(kind).label,
                                                       "can_create": services.eligible_properties(request.profile, kind).exists()})


@profile_required("owner")
def my_interior(request):
    return my_tenders(request, "interior")


@profile_required("owner")
def tender_create(request, kind):
    if kind not in Tender.Kind.values:
        raise Http404
    props = services.eligible_properties(request.profile, kind)
    if not props.exists():
        what = _("a plot") if kind == "development" else _("a complete or semi-complete building or flat")
        messages.info(request, _("First post %(w)s under My properties.") % {"w": what})
        return redirect("listings:create")
    initial = {}
    if request.GET.get("property"):
        initial["property"] = request.GET["property"]
    form = TenderForm(request.POST or None, kind=kind, properties=props, initial=initial)
    if request.method == "POST" and form.is_valid():
        if not request.profile.is_paid_active:
            messages.warning(request, _("Your owner registration must be active to publish a tender."))
            return redirect("payments:pay_registration")
        t = form.save(commit=False)
        t.owner, t.kind = request.profile, kind
        t.save()
        form.save_m2m()
        services.publish(t)
        if t.status == Tender.Status.OPEN:
            messages.success(request, _("Your tender is open. Registered companies have been told."))
        else:
            messages.info(request, _("Your tender will open after a quick review, because the property is not yet verified."))
        return redirect("bidding:tender", pk=t.pk)
    return render(request, "bidding/tender_form.html", {"form": form, "kind": kind, "kind_label": Tender.Kind(kind).label})


def _tender_for(request, pk):
    t = get_object_or_404(Tender.objects.select_related("property__sector", "owner__user"), pk=pk)
    t.refresh_state()
    return t


@profile_required()
def tender(request, pk):
    t = _tender_for(request, pk)
    p = request.profile
    if p.pk == t.owner_id:
        return _owner_view(request, t)
    if p.kind == "developer":
        return _developer_view(request, t)
    raise Http404


def _owner_view(request, t):
    bids = t.live_bids().select_related("developer__user").order_by("submitted_at")
    infos = {i.profile_id: i for i in DeveloperInfo.objects.filter(profile__in=[b.developer_id for b in bids])}
    for b in bids:
        b.info = infos.get(b.developer_id)
        b.n_portfolio = b.developer.portfolio.count()
    ctx = {"t": t, "bids": bids, "show_prices": t.prices_visible_to_owner,
           "questions": t.questions.all(), "is_owner": True}
    return render(request, "bidding/tender_owner.html", ctx)


def _developer_view(request, t):
    dev = request.profile
    if t.status in (Tender.Status.DRAFT, Tender.Status.IN_REVIEW):
        raise Http404
    if t.invite_only and not t.invited.filter(pk=dev.pk).exists():
        raise Http404
    bid = Bid.objects.filter(tender=t, developer=dev).first()
    reason = None
    try:
        services.can_bid(t, dev)
    except BidError as e:
        reason = str(e)
    form = None
    if not reason and (not bid or bid.status != Bid.Status.WITHDRAWN or t.is_open):
        form = BidForm(request.POST or None, request.FILES or None, tender=t, instance=bid)
        if request.method == "POST" and request.POST.get("form") == "bid" and form.is_valid():
            try:
                bid = services.save_bid(t, dev, form)
                messages.success(request, _("Your bid has been submitted. Other companies cannot see it."))
                return redirect("bidding:tender", pk=t.pk)
            except BidError as e:
                messages.error(request, str(e))
    qform = QuestionForm(request.POST if request.POST.get("form") == "question" else None)
    if request.method == "POST" and request.POST.get("form") == "question" and qform.is_valid():
        q = qform.save(commit=False)
        q.tender, q.asked_by = t, dev
        q.save()
        notify(t.owner, "New question on your tender", f'A company asked a question about "{t.title}".',
               reverse("bidding:tender", args=[t.pk]))
        messages.success(request, _("Question sent. The answer will be visible to every bidder."))
        return redirect("bidding:tender", pk=t.pk)
    return render(request, "bidding/tender_developer.html", {
        "t": t, "bid": bid, "form": form, "reason": reason, "qform": qform,
        "questions": t.questions.exclude(answer=""), "my_questions": t.questions.filter(asked_by=dev, answer=""),
        "revisions": bid.revisions.all() if bid else []})


@profile_required("owner")
@require_POST
def tender_action(request, pk):
    t = get_object_or_404(Tender, pk=pk, owner=request.profile)
    t.refresh_state()
    act = request.POST.get("action")
    try:
        if act == "shortlist":
            services.shortlist(t, [int(i) for i in request.POST.getlist("bids") if i.isdigit()])
            messages.success(request, _("Shortlist saved."))
        elif act == "final_round":
            services.start_final_round(t, int(request.POST.get("hours") or 48))
            messages.success(request, _("Shortlisted companies have been asked for final offers."))
        elif act == "award":
            bid = get_object_or_404(Bid, pk=request.POST.get("bid"), tender=t)
            project = services.award(t, bid)
            messages.success(request, _("Awarded. A project page has been created."))
            return redirect("bidding:project", pk=project.pk)
        elif act == "cancel":
            reason = request.POST.get("reason", "").strip()
            if not reason:
                raise BidError(_("Give a reason for cancelling."))
            services.cancel(t, reason)
            messages.info(request, _("Tender cancelled. Bidders have been told."))
        elif act == "extend" and t.status == Tender.Status.OPEN:
            from datetime import timedelta
            t.closes_at += timedelta(days=int(request.POST.get("days") or 7))
            t.save(update_fields=["closes_at"])
            for b in t.live_bids():
                notify(b.developer, "Tender closing date extended", f'"{t.title}" now closes on {timezone.localtime(t.closes_at):%d %b %Y}.')
            messages.success(request, _("Closing date extended."))
        elif act == "answer":
            q = get_object_or_404(TenderQuestion, pk=request.POST.get("question"), tender=t)
            q.answer, q.answered_at = request.POST.get("answer", "").strip(), timezone.now()
            q.save()
            for b in t.live_bids():
                notify(b.developer, "A tender question was answered", f'New answer on "{t.title}".',
                       reverse("bidding:tender", args=[t.pk]))
            messages.success(request, _("Answer published to all bidders."))
    except BidError as e:
        messages.error(request, str(e))
    return redirect("bidding:tender", pk=pk)


@profile_required()
def bid_file(request, pk):
    bid = get_object_or_404(Bid.objects.select_related("tender"), pk=pk)
    p = request.profile
    allowed = p.pk == bid.developer_id or (p.pk == bid.tender.owner_id and bid.tender.prices_visible_to_owner)
    if not allowed:
        raise Http404
    return serve_private(request, bid.attachment, f"Proposal of bid #{bid.pk}")


# ------------------------------------------------------------------ developer


@profile_required("developer")
def tender_list(request):
    qs = services.open_tenders_for(request.profile).select_related("property__sector").prefetch_related("property__photos")
    kind = request.GET.get("kind")
    if kind in Tender.Kind.values:
        qs = qs.filter(kind=kind)
    sector = request.GET.get("sector")
    if sector and sector.isdigit():
        qs = qs.filter(property__sector_id=sector)
    mine = set(request.profile.bids.values_list("tender_id", flat=True))
    from core.models import Sector
    from django.db.models import Count
    qs = qs.annotate(n_bids=Count("bids"))
    return render(request, "bidding/tender_list.html", {"tenders": qs.order_by("closes_at"), "mine": mine,
                                                        "kind": kind, "sectors": Sector.objects.filter(is_active=True),
                                                        "sector": sector})


@profile_required("developer")
def my_bids(request):
    bids = request.profile.bids.select_related("tender__property__sector").order_by("-submitted_at")
    for b in bids:
        b.tender.refresh_state()
    return render(request, "bidding/my_bids.html", {"bids": bids})


@profile_required("developer")
@require_POST
def withdraw_bid(request, pk):
    bid = get_object_or_404(Bid, pk=pk, developer=request.profile)
    try:
        services.withdraw(bid)
        messages.info(request, _("Bid withdrawn. You may bid again before closing."))
    except BidError as e:
        messages.error(request, str(e))
    return redirect("bidding:tender", pk=bid.tender_id)


@profile_required("developer")
def portfolio(request):
    info, _c = DeveloperInfo.objects.get_or_create(profile=request.profile)
    iform = DeveloperInfoForm(request.POST if request.POST.get("form") == "info" else None, instance=info, prefix="i")
    pform = PortfolioForm(request.POST if request.POST.get("form") == "project" else None,
                          request.FILES if request.POST.get("form") == "project" else None, prefix="p")
    if request.method == "POST":
        if request.POST.get("form") == "info" and iform.is_valid():
            iform.save()
            messages.success(request, _("Company details saved."))
            return redirect("bidding:portfolio")
        if request.POST.get("form") == "project" and pform.is_valid():
            pp = pform.save(commit=False)
            pp.developer = request.profile
            if pp.image:
                from core.images import clean_image
                content, _h = clean_image(pp.image)
                pp.image.save("p.jpg", content, save=False)
            pp.save()
            messages.success(request, _("Project added to your portfolio."))
            return redirect("bidding:portfolio")
        if request.POST.get("form") == "delete":
            PortfolioProject.objects.filter(pk=request.POST.get("pk"), developer=request.profile).delete()
            return redirect("bidding:portfolio")
    return render(request, "bidding/portfolio.html", {"iform": iform, "pform": pform,
                                                      "items": request.profile.portfolio.all()})


@profile_required()
def company(request, pk):
    dev = get_object_or_404(Profile, pk=pk, kind="developer")
    info = DeveloperInfo.objects.filter(profile=dev).first()
    done = dev.dev_projects.filter(status="completed").count()
    return render(request, "bidding/company.html", {"dev": dev, "info": info, "items": dev.portfolio.all(),
                                                    "done_here": done})


# ------------------------------------------------------------------ projects


@profile_required("owner", "developer")
def projects(request):
    p = request.profile
    qs = Project.objects.filter(Q(owner=p) | Q(developer=p)).select_related("owner", "developer", "tender")
    return render(request, "bidding/projects.html", {"projects": qs})


def _project(request, pk):
    pr = get_object_or_404(Project.objects.select_related("owner__user", "developer__user", "tender", "bid"), pk=pk)
    if not pr.party(request.profile):
        raise Http404
    return pr


@profile_required("owner", "developer")
def project(request, pk):
    pr = _project(request, pk)
    me = request.profile
    is_owner = me.pk == pr.owner_id
    other = pr.developer if is_owner else pr.owner
    url = reverse("bidding:project", args=[pk])
    if request.method == "POST":
        f = request.POST.get("form")
        if f == "progress" and not is_owner:
            form = ProgressForm(request.POST, request.FILES, project=pr)
            if form.is_valid():
                post = form.save(commit=False)
                post.project, post.author = pr, me
                if post.photo:
                    from core.images import clean_image
                    content, _h = clean_image(post.photo)
                    post.photo.save("p.jpg", content, save=False)
                post.save()
                if post.milestone and post.milestone.status in ("pending", "queried"):
                    post.milestone.status = Milestone.Status.SUBMITTED
                    post.milestone.save()
                notify(other, "Project update", f'New progress on "{pr.title}".', url)
        elif f == "milestone_decision" and is_owner:
            m = get_object_or_404(Milestone, pk=request.POST.get("milestone"), project=pr)
            if request.POST.get("decision") == "accept":
                m.status, m.completed_at, m.owner_comment = Milestone.Status.ACCEPTED, timezone.now(), ""
            else:
                m.status, m.owner_comment = Milestone.Status.QUERIED, request.POST.get("comment", "")[:255]
            m.save()
            notify(other, "Milestone reviewed", f'"{m.title}" is now {m.get_status_display().lower()}.', url)
        elif f == "milestone_add":
            form = MilestoneForm(request.POST)
            if form.is_valid():
                m = form.save(commit=False)
                m.project, m.order = pr, pr.milestones.count()
                m.save()
        elif f == "variation":
            form = VariationForm(request.POST)
            if form.is_valid():
                v = form.save(commit=False)
                v.project, v.requested_by = pr, me
                v.save()
                notify(other, "Change requested", f'A change to "{pr.title}" needs your answer.', url)
        elif f == "variation_decision":
            v = get_object_or_404(Variation, pk=request.POST.get("variation"), project=pr, status="pending")
            if v.requested_by_id == me.pk:
                messages.error(request, _("The other side must answer this change."))
            else:
                v.status = "accepted" if request.POST.get("decision") == "accept" else "declined"
                v.decided_at = timezone.now()
                v.save()
                if v.status == "accepted" and v.days_change and pr.planned_finish:
                    from datetime import timedelta
                    pr.planned_finish += timedelta(days=v.days_change)
                    pr.save(update_fields=["planned_finish"])
        elif f == "offline":
            form = OfflinePaymentForm(request.POST, project=pr)
            if form.is_valid():
                op = form.save(commit=False)
                op.project, op.recorded_by = pr, me
                op.save()
                notify(other, "Payment recorded", f"A payment of BDT {op.amount} was recorded on \"{pr.title}\". Please confirm it.", url)
        elif f == "offline_confirm":
            op = get_object_or_404(OffPlatformPayment, pk=request.POST.get("payment"), project=pr)
            if op.recorded_by_id != me.pk:
                op.confirmed_by_other = True
                op.save()
        elif f == "agreement" and request.FILES.get("agreement"):
            pr.agreement = request.FILES["agreement"]
            pr.full_clean(exclude=["tender", "bid", "owner", "developer"])
            pr.save()
            notify(other, "Agreement uploaded", f'The signed agreement for "{pr.title}" has been uploaded.', url)
        elif f == "close" and is_owner:
            pr.status = Project.Status.COMPLETED
            pr.handover_date = request.POST.get("handover_date") or timezone.localdate()
            pr.defect_list = request.POST.get("defects", "")
            pr.save()
            info, _c = DeveloperInfo.objects.get_or_create(profile=pr.developer)
            info.completed_projects += 1
            info.save()
            notify(other, "Project closed", f'"{pr.title}" was closed with handover.', url)
        return redirect("bidding:project", pk=pk)
    paid = sum(o.amount for o in pr.offline_payments.all())
    return render(request, "bidding/project.html", {
        "pr": pr, "is_owner": is_owner, "other": other, "milestones": pr.milestones.all(),
        "posts": pr.posts.select_related("milestone", "author")[:30], "variations": pr.variations.all(),
        "offline": pr.offline_payments.all(), "paid_total": paid,
        "progress_form": ProgressForm(project=pr), "milestone_form": MilestoneForm(),
        "variation_form": VariationForm(), "offline_form": OfflinePaymentForm(project=pr)})


@profile_required("owner", "developer")
def agreement_file(request, pk):
    pr = _project(request, pk)
    return serve_private(request, pr.agreement, f"Agreement of project #{pr.pk}")


# ------------------------------------------------------------------ site visits


@profile_required()
def visit_request(request, property_pk):
    prop = get_object_or_404(Property.objects.visible(), pk=property_pk)
    if not request.profile.is_paid_active:
        messages.info(request, _("Site visits need an active registration."))
        return redirect("payments:pay_registration")
    if prop.owner.user_id == request.user.id:
        raise Http404
    form = VisitForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        v = form.save(commit=False)
        v.property, v.visitor = prop, request.profile
        v.save()
        notify(prop.owner, "New site visit request",
               f'{request.user.full_name} would like to see "{prop.title}" on '
               f"{timezone.localtime(v.when):%d %b, %I:%M %p}.", reverse("bidding:visits"))
        messages.success(request, _("Request sent. The owner will accept or suggest another time."))
        return redirect("bidding:visits")
    return render(request, "visits/request.html", {"p": prop, "form": form})


@profile_required()
def visits(request):
    p = request.profile
    incoming = SiteVisit.objects.filter(property__owner=p).select_related("property", "visitor__user") \
        if p.kind == "owner" else SiteVisit.objects.none()
    outgoing = SiteVisit.objects.filter(visitor=p).select_related("property__sector")
    return render(request, "visits/list.html", {"incoming": incoming, "outgoing": outgoing})


@profile_required()
@require_POST
def visit_action(request, pk):
    v = get_object_or_404(SiteVisit.objects.select_related("property__owner", "visitor"), pk=pk)
    me = request.profile
    act = request.POST.get("action")
    is_owner = v.property.owner_id == me.pk
    if not is_owner and v.visitor_id != me.pk:
        raise Http404
    if is_owner and act in ("accept", "decline", "reschedule", "done"):
        if act == "reschedule":
            from datetime import datetime
            try:
                v.when = timezone.make_aware(datetime.strptime(request.POST.get("when", ""), "%Y-%m-%dT%H:%M"))
            except ValueError:
                messages.error(request, _("Choose a new date and time."))
                return redirect("bidding:visits")
        v.status = {"accept": "accepted", "decline": "declined", "reschedule": "rescheduled", "done": "done"}[act]
        v.owner_note = request.POST.get("note", "")[:255]
        v.representative = request.POST.get("representative", v.representative)[:120]
        v.save()
        notify(v.visitor, "Site visit update", f'Your visit to "{v.property.title}" is {v.get_status_display().lower()} '
               f"({timezone.localtime(v.when):%d %b, %I:%M %p}).", reverse("bidding:visits"))
    elif not is_owner and act in ("cancel", "confirm_new", "feedback"):
        if act == "cancel":
            v.status = "cancelled"
        elif act == "confirm_new" and v.status == "rescheduled":
            v.status = "accepted"
        elif act == "feedback":
            v.feedback = request.POST.get("feedback", "")[:255]
        v.save()
        notify(v.property.owner, "Site visit update", f'Visit to "{v.property.title}": {v.get_status_display().lower()}.',
               reverse("bidding:visits"))
    return redirect("bidding:visits")


# ------------------------------------------------------------------ staff


@staff_required("bidding.review_tender")
def review_queue(request):
    if request.method == "POST":
        t = get_object_or_404(Tender, pk=request.POST.get("tender"), status=Tender.Status.IN_REVIEW)
        if request.POST.get("decision") == "approve":
            services.approve(t, request.user)
        else:
            t.status, t.review_note = Tender.Status.DRAFT, request.POST.get("note", "")[:255]
            t.save()
            notify(t.owner, "Tender returned", f'"{t.title}" needs changes: {t.review_note}')
        return redirect("bidding:review_queue")
    items = Tender.objects.filter(status=Tender.Status.IN_REVIEW).select_related("owner", "property__sector")
    return render(request, "bidding/review_queue.html", {"items": items})
