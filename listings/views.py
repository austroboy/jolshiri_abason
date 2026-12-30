from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.decorators import profile_required
from core.staff import staff_required
from verification.services import serve_private

from . import services
from .forms import OwnershipDocumentForm, PhotoUploadForm, PropertyForm
from .models import OwnershipDocument, Property, PropertyPhoto, SavedProperty, SavedSearch

COMPARE_KEY = "compare_ids"


def _feed_qs():
    return Property.objects.visible().select_related("sector", "owner").prefetch_related("photos")


def search(request):
    qs, form = services.filter_properties(_feed_qs(), request.GET)
    page = Paginator(qs, 12).get_page(request.GET.get("page"))
    saved_ids = set()
    if request.user.is_authenticated:
        saved_ids = set(request.user.saved_properties.values_list("property_id", flat=True))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "listings/search.html", {
        "form": form, "page": page, "saved_ids": saved_ids, "params": params.urlencode(),
        "full": services.can_see_full(request), "total": qs.count()})


def detail(request, pk):
    prop = get_object_or_404(Property.objects.select_related("sector", "owner__user"), pk=pk)
    is_owner = request.user.is_authenticated and prop.owner.user_id == request.user.id
    if not prop.is_live and not is_owner and not request.user.has_perm("listings.review_property"):
        raise Http404
    if not request.user.is_authenticated:
        # SRS HOM-02: guests register first, then come back to this post.
        messages.info(request, _("Register to see the full details of this property."))
        return redirect(f"{reverse('accounts:register')}?next={prop.get_absolute_url()}")
    full = is_owner or services.can_see_full(request)
    if full and not is_owner:
        seen = request.session.setdefault("seen_props", [])
        if pk not in seen:
            Property.objects.filter(pk=pk).update(views_count=prop.views_count + 1)
            request.session["seen_props"] = (seen + [pk])[-200:]
    saved = request.user.saved_properties.filter(property=prop).exists()
    from django.db.models import Case, IntegerField, When
    similar = _feed_qs().filter(kind=prop.kind).exclude(pk=pk).annotate(
        same=Case(When(sector=prop.sector, then=0), default=1, output_field=IntegerField())).order_by("same", "-published_at")[:3]
    return render(request, "listings/detail.html", {
        "p": prop, "full": full, "is_owner": is_owner, "saved": saved, "similar": similar,
        "photos": prop.photos.all(), "in_compare": pk in request.session.get(COMPARE_KEY, []),
        "show_private": is_owner or request.user.has_perm("listings.view_private_location")})


@profile_required()
@require_POST
def toggle_save(request, pk):
    if not services.can_see_full(request):
        messages.info(request, _("Saving needs an active registration."))
        return redirect("listings:detail", pk=pk)
    prop = get_object_or_404(Property.objects.visible(), pk=pk)
    obj = SavedProperty.objects.filter(user=request.user, property=prop).first()
    if obj:
        obj.delete()
        messages.info(request, _("Removed from saved."))
    else:
        SavedProperty.objects.create(user=request.user, property=prop)
        messages.success(request, _("Saved."))
    return redirect(request.POST.get("next") or prop.get_absolute_url())


@profile_required()
def saved(request):
    items = request.user.saved_properties.select_related("property__sector").prefetch_related("property__photos")
    return render(request, "listings/saved.html", {"items": items, "searches": request.user.saved_searches.all()})


@profile_required()
@require_POST
def save_search(request):
    params = {k: v for k, v in request.POST.items() if k not in ("csrfmiddlewaretoken", "name") and v}
    name = request.POST.get("name") or _("My search")
    SavedSearch.objects.create(user=request.user, name=name[:100], params=params)
    messages.success(request, _("Search saved. We will email you when a new match is posted."))
    return redirect("listings:saved")


@profile_required()
@require_POST
def delete_search(request, pk):
    SavedSearch.objects.filter(pk=pk, user=request.user).delete()
    return redirect("listings:saved")


@profile_required()
@require_POST
def toggle_compare(request, pk):
    ids = request.session.get(COMPARE_KEY, [])
    if pk in ids:
        ids.remove(pk)
    elif len(ids) >= 4:
        messages.warning(request, _("You can compare up to four properties."))
    else:
        ids.append(pk)
    request.session[COMPARE_KEY] = ids
    return redirect(request.POST.get("next") or "listings:compare")


@profile_required()
def compare(request):
    if not services.can_see_full(request):
        return redirect("payments:pay_registration")
    ids = request.session.get(COMPARE_KEY, [])
    props = list(_feed_qs().filter(pk__in=ids))
    rows = [
        (_("Type"), [p.get_kind_display() for p in props]), (_("Sector"), [p.sector for p in props]),
        (_("Size"), [p.size_label for p in props]),
        (_("Price (BDT)"), [p.asking_price for p in props]),
        (_("Price per katha"), [p.price_per_katha for p in props]),
        (_("Price per sq ft"), [p.price_per_sqft for p in props]),
        (_("Floors"), [p.floors for p in props]), (_("Bedrooms"), [p.bedrooms for p in props]),
        (_("Facing"), [p.get_facing_display() for p in props]),
        (_("Completion"), [p.get_completion_display() for p in props]),
        (_("Lift"), [p.has_lift for p in props]), (_("Parking"), [p.parking_spaces for p in props]),
    ]
    return render(request, "listings/compare.html", {"props": props, "rows": rows})


# ------------------------------------------------------------------ owner

def _own(request, pk):
    return get_object_or_404(Property, pk=pk, owner=request.profile)


@profile_required("owner")
def my_properties(request):
    props = request.profile.properties.select_related("sector").prefetch_related("photos")\
        .annotate(n_saves=Count("saves"))
    return render(request, "listings/mine.html", {"props": props})


@profile_required("owner")
def create(request, kind=None):
    if kind not in Property.Kind.values:
        return render(request, "listings/choose_kind.html", {"kinds": Property.Kind.choices})
    form = PropertyForm(request.POST or None, kind=kind)
    if request.method == "POST" and form.is_valid():
        prop = form.save(commit=False)
        prop.owner, prop.kind = request.profile, kind
        prop.save()
        messages.success(request, _("Saved as a draft. Now add photos and ownership papers."))
        return redirect("listings:photos", pk=prop.pk)
    return render(request, "listings/form.html", {"form": form, "kind": kind, "kind_label": Property.Kind(kind).label})


@profile_required("owner")
def edit(request, pk):
    prop = _own(request, pk)
    if prop.status == Property.Status.SOLD:
        messages.info(request, _("A sold property cannot be edited."))
        return redirect("listings:mine")
    old = Property.objects.get(pk=pk)
    form = PropertyForm(request.POST or None, instance=prop, kind=prop.kind)
    if request.method == "POST" and form.is_valid():
        prop = form.save(commit=False)
        material = services.log_changes(prop, old, request.user)
        if material and prop.status == Property.Status.PUBLISHED:
            # SRS LST-12: price, size or location changes go back through review.
            services.submit(prop)
            messages.info(request, _("Saved. Because price, size or location changed, the listing is reviewed again."))
        else:
            prop.save()
            messages.success(request, _("Saved."))
        return redirect("listings:mine")
    return render(request, "listings/form.html", {"form": form, "kind": prop.kind, "kind_label": prop.get_kind_display(),
                                                  "prop": prop})


@profile_required("owner")
def photos(request, pk):
    prop = _own(request, pk)
    form = PhotoUploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "upload" and form.is_valid():
            n = services.add_photos(prop, form.cleaned_data["photos"])
            messages.success(request, _("%(n)s photo(s) added.") % {"n": n})
        elif action in ("cover", "delete", "up", "down"):
            ph = get_object_or_404(PropertyPhoto, pk=request.POST.get("photo"), property=prop)
            if action == "cover":
                prop.photos.update(is_cover=False)
                ph.is_cover = True
                ph.save()
            elif action == "delete":
                ph.image.delete(save=False)
                ph.delete()
            else:
                items = list(prop.photos.order_by("order", "id"))
                i = items.index(ph)
                j = i - 1 if action == "up" else i + 1
                if 0 <= j < len(items):
                    items[i], items[j] = items[j], items[i]
                for n, it in enumerate(items):
                    PropertyPhoto.objects.filter(pk=it.pk).update(order=n)
        return redirect("listings:photos", pk=pk)
    doc_form = OwnershipDocumentForm()
    return render(request, "listings/photos.html", {"p": prop, "form": form, "doc_form": doc_form,
                                                    "photo_list": prop.photos.order_by("order", "id"),
                                                    "max": services.MAX_PHOTOS})


@profile_required("owner")
@require_POST
def upload_document(request, pk):
    prop = _own(request, pk)
    form = OwnershipDocumentForm(request.POST, request.FILES)
    if form.is_valid():
        doc = form.save(commit=False)
        doc.property = prop
        doc.original_name = request.FILES["file"].name[:200]
        doc.save()
        messages.success(request, _("Ownership document uploaded."))
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("listings:photos", pk=pk)


def ownership_document(request, pk):
    doc = get_object_or_404(OwnershipDocument.objects.select_related("property__owner"), pk=pk)
    if not request.user.is_authenticated:
        raise Http404
    if doc.property.owner.user_id != request.user.id and not request.user.has_perm("listings.view_private_location"):
        raise Http404
    return serve_private(request, doc.file, f"Ownership paper of listing #{doc.property_id}")


@profile_required("owner")
@require_POST
def action(request, pk):
    prop = _own(request, pk)
    act = request.POST.get("action")
    S = Property.Status
    if act == "submit":
        if not request.profile.is_paid_active:
            messages.warning(request, _("Your owner registration must be active before a listing can be published."))
            return redirect("payments:pay_registration")
        if not prop.photos.exists():
            messages.error(request, _("Add at least one photo first."))
            return redirect("listings:photos", pk=pk)
        if not prop.documents.exists():
            messages.error(request, _("Upload at least one ownership document first."))
            return redirect("listings:photos", pk=pk)
        if prop.status in (S.DRAFT, S.REJECTED, S.PAUSED, S.EXPIRED):
            services.submit(prop)
            messages.success(request, _("Sent for review. Usually done within one working day."))
    elif act == "pause" and prop.status in (S.PUBLISHED, S.NEGOTIATION):
        prop.status = S.PAUSED
        prop.save()
    elif act == "resume" and prop.status == S.PAUSED and prop.published_at:
        prop.status = S.PUBLISHED
        prop.last_confirmed_at = timezone.now()
        prop.save()
    elif act == "negotiation" and prop.status == S.PUBLISHED:
        prop.status = S.NEGOTIATION
        prop.save()
    elif act == "confirm" and prop.status == S.PUBLISHED:
        prop.last_confirmed_at = timezone.now()
        prop.save()
        messages.success(request, _("Thank you. The listing stays live."))
    elif act in ("sold_platform", "sold_elsewhere", "withdrawn"):
        prop.outcome = act
        prop.status = S.SOLD if act != "withdrawn" else S.PAUSED
        prop.save()
        messages.success(request, _("Outcome recorded."))
    elif act == "delete" and prop.status in (S.DRAFT, S.REJECTED):
        for ph in prop.photos.all():
            ph.image.delete(save=False)
        prop.delete()
        messages.info(request, _("Draft deleted."))
    return redirect("listings:mine")


# ------------------------------------------------------------------ staff

@staff_required("listings.review_property")
def review_queue(request):
    status = request.GET.get("status", "in_review")
    items = Property.objects.filter(status=status).select_related("owner__user", "sector")\
        .prefetch_related("photos").order_by("submitted_at")
    counts = {s: Property.objects.filter(status=s).count() for s in ("in_review", "published", "rejected")}
    return render(request, "listings/review_queue.html", {"items": items, "status": status, "counts": counts})


@staff_required("listings.review_property")
def review(request, pk):
    prop = get_object_or_404(Property.objects.select_related("owner__user", "sector", "master_plot"), pk=pk)
    if request.method == "POST":
        note = request.POST.get("note", "").strip()
        if request.POST.get("decision") == "approve":
            services.publish(prop, request.user, note)
            messages.success(request, _("Published."))
        elif note:
            services.reject(prop, request.user, note)
            messages.success(request, _("Returned to the owner."))
        else:
            messages.error(request, _("Give the owner a reason."))
            return redirect("listings:review", pk=pk)
        return redirect("listings:review_queue")
    services.detect_flags(prop)
    Property.objects.filter(pk=pk).update(flags=prop.flags, master_plot=prop.master_plot)
    return render(request, "listings/review.html", {"p": prop, "photos": prop.photos.all(),
                                                    "docs": prop.documents.all(), "changes": prop.changes.all()[:10]})


# ---------------------------------------------------------------- buyer requests ("wanted" posts)
def wanted_list(request):
    from .models import WantedPost
    qs = WantedPost.objects.filter(status="open", expires_on__gte=timezone.localdate()).select_related("sector", "author__user")
    mine = request.GET.get("mine") and request.user.is_authenticated
    if mine:
        qs = WantedPost.objects.filter(author__user=request.user).select_related("sector")
    for key in ("kind", "purpose"):
        if request.GET.get(key):
            qs = qs.filter(**{key: request.GET[key]})
    if request.GET.get("sector", "").isdigit():
        qs = qs.filter(sector_id=int(request.GET["sector"]))
    from core.models import Sector
    page = Paginator(qs, 18).get_page(request.GET.get("page"))
    return render(request, "listings/wanted_list.html", {
        "page": page, "mine": mine, "total": qs.count(), "sectors": Sector.objects.filter(is_active=True)})


@profile_required()
def wanted_new(request):
    from datetime import timedelta

    from .forms import WantedForm
    if not services.can_see_full(request):
        messages.info(request, _("Posting a buyer request needs an active registration."))
        return redirect("listings:wanted_list")
    form = WantedForm(request.POST or None, initial={"kind": request.GET.get("kind", "flat")})
    if request.method == "POST" and form.is_valid():
        w = form.save(commit=False)
        w.author = request.profile
        w.expires_on = timezone.localdate() + timedelta(days=60)
        w.save()
        n = w.matches().count()
        messages.success(request, _("Your request is posted. Owners with a match can message you.")
                         + (" " + _("%(n)s listings already match it.") % {"n": n} if n else ""))
        return redirect(w.get_absolute_url())
    return render(request, "listings/wanted_form.html", {"form": form})


def wanted_detail(request, pk):
    from .models import WantedPost
    w = get_object_or_404(WantedPost.objects.select_related("sector", "author__user"), pk=pk)
    is_author = request.user.is_authenticated and w.author.user_id == request.user.id
    if w.status != "open" and not is_author:
        raise Http404
    matches = w.matches().select_related("sector").prefetch_related("photos")[:6]
    my_matches = []
    if request.user.is_authenticated and not is_author:
        my_matches = [p for p in w.matches().filter(owner__user=request.user)[:5]]
    return render(request, "listings/wanted_detail.html", {
        "w": w, "is_author": is_author, "matches": matches, "my_matches": my_matches,
        "can_contact": request.user.is_authenticated and not is_author and services.can_see_full(request)})


@profile_required()
@require_POST
def wanted_close(request, pk):
    from .models import WantedPost
    w = get_object_or_404(WantedPost, pk=pk, author__user=request.user)
    w.status = "found" if request.POST.get("found") else "closed"
    w.save(update_fields=["status", "updated_at"])
    messages.success(request, _("Request closed."))
    return redirect(w.get_absolute_url())
