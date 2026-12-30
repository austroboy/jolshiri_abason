from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.images import clean_image, hamming
from core.models import Plot

from .forms import SearchForm
from .models import Property, PropertyChange, PropertyPhoto, SavedSearch

MAX_PHOTOS = 30


def filter_properties(qs, data):
    """Apply search filters. data is a dict of GET-style values."""
    form = SearchForm(data)
    if not form.is_valid():
        return qs, form
    d = form.cleaned_data
    if d.get("q"):
        import re as _re
        m = _re.fullmatch(r"\s*(?:ja[-\s]?)?(?:plt|bld|flt|prp)?[-\s]?0*(\d{1,7})\s*", d["q"], _re.I)
        if m and _re.search(r"[a-z]", d["q"], _re.I):  # a listing number such as JA-FLT-00012
            qs = qs.filter(pk=int(m.group(1)))
        else:
            qs = qs.filter(Q(title__icontains=d["q"]) | Q(description__icontains=d["q"]))
    if d.get("kind"):
        qs = qs.filter(kind=d["kind"])
    if d.get("sector"):
        qs = qs.filter(sector=d["sector"])
    if d.get("purpose") == "sale":
        qs = qs.filter(for_sale=True)
    elif d.get("purpose") == "rent":
        qs = qs.filter(for_rent=True)
    elif d.get("purpose") == "developer":
        qs = qs.filter(for_developer=True)
    if d.get("road"):
        qs = qs.filter(road__iexact=d["road"].strip())
    price_field = "rent_amount" if d.get("purpose") == "rent" else "asking_price"
    if d.get("min_price") is not None:
        qs = qs.filter(**{price_field + "__gte": d["min_price"]})
    if d.get("max_price") is not None:
        qs = qs.filter(**{price_field + "__lte": d["max_price"]})
    if d.get("min_katha") is not None:
        qs = qs.filter(size_katha__gte=d["min_katha"])
    if d.get("min_sqft") is not None:
        qs = qs.filter(size_sqft__gte=d["min_sqft"])
    if d.get("bedrooms") is not None:
        qs = qs.filter(bedrooms__gte=d["bedrooms"])
    if d.get("min_floors") is not None:
        qs = qs.filter(floors__gte=d["min_floors"])
    if d.get("completion"):
        qs = qs.filter(completion=d["completion"])
    if d.get("facing"):
        qs = qs.filter(facing=d["facing"])
    if d.get("corner"):
        qs = qs.filter(is_corner=True)
    if d.get("lift"):
        qs = qs.filter(has_lift=True)
    order = {"price_low": ["asking_price"], "price_high": ["-asking_price"],
             "size": ["-size_katha", "-size_sqft"]}.get(d.get("sort"), ["-is_featured", "-published_at"])
    if d.get("purpose") == "rent" and d.get("sort") in ("price_low", "price_high"):
        order = ["rent_amount" if d["sort"] == "price_low" else "-rent_amount"]
    return qs.order_by(*order), form


def add_photos(prop, files):
    existing = prop.photos.count()
    added = 0
    for f in files[: max(0, MAX_PHOTOS - existing)]:
        content, ahash = clean_image(f)
        photo = PropertyPhoto(property=prop, ahash=ahash, order=existing + added, is_cover=(existing + added == 0))
        photo.image.save("p.jpg", content, save=True)
        added += 1
    return added


def detect_flags(prop):
    """Warnings for the reviewer: plot already claimed, photos used elsewhere (SRS LST-10, VER-04)."""
    flags = []
    plot = Plot.objects.filter(sector=prop.sector, road__iexact=prop.road.strip(), plot_no__iexact=prop.plot_no.strip()).first()
    prop.master_plot = plot
    if not plot:
        flags.append("Plot not found in the Authority's master data")
    others = Property.objects.filter(sector=prop.sector, road__iexact=prop.road.strip(), plot_no__iexact=prop.plot_no.strip())\
        .exclude(pk=prop.pk).exclude(owner=prop.owner).exclude(status__in=[Property.Status.REJECTED, Property.Status.SOLD])
    if others.exists():
        flags.append(f"Plot also claimed by another owner (listing #{others.first().pk})")
    hashes = list(prop.photos.values_list("ahash", flat=True))
    if hashes:
        for other in PropertyPhoto.objects.exclude(property__owner=prop.owner).exclude(ahash="").values_list("ahash", "property_id"):
            if any(hamming(h, other[0]) <= 4 for h in hashes):
                flags.append(f"A photo looks like one in listing #{other[1]}")
                break
    if not prop.documents.exists():
        flags.append("No ownership document uploaded")
    prop.flags = flags
    return flags


def log_changes(prop, old, user):
    material = False
    for field in Property.MATERIAL_FIELDS:
        a, b = getattr(old, field), getattr(prop, field)
        if a != b:
            PropertyChange.objects.create(property=prop, field=field, old_value=str(a or "")[:120],
                                          new_value=str(b or "")[:120], by=user)
            material = True
    return material


@transaction.atomic
def submit(prop):
    detect_flags(prop)
    prop.status = Property.Status.IN_REVIEW
    prop.submitted_at = timezone.now()
    prop.save()


@transaction.atomic
def publish(prop, officer, note=""):
    first = prop.published_at is None
    prop.status = Property.Status.PUBLISHED
    prop.published_at = prop.published_at or timezone.now()
    prop.last_confirmed_at = timezone.now()
    prop.reviewed_by, prop.review_note = officer, note
    prop.save()
    _email(prop.owner, "Your listing is live", f'"{prop.title}" is now visible to members.')
    if first:
        transaction.on_commit(lambda: alert_saved_searches(prop))


def reject(prop, officer, note):
    prop.status = Property.Status.REJECTED
    prop.reviewed_by, prop.review_note = officer, note
    prop.save()
    _email(prop.owner, "Your listing needs changes", f'"{prop.title}" was not published. Reason: {note}')


def _email(profile, subject, body):
    send_mail(subject, f"Dear {profile.user.full_name},\n\n{body}\n\nJolshiri Abashon",
              settings.DEFAULT_FROM_EMAIL, [profile.user.email], fail_silently=True)


def alert_saved_searches(prop):
    sent = 0
    for s in SavedSearch.objects.filter(alert=True).select_related("user"):
        if s.user_id == prop.owner.user_id:
            continue
        qs, _f = filter_properties(Property.objects.filter(pk=prop.pk), s.params)
        if qs.exists():
            send_mail(f"New match for \"{s.name}\"", f"A new {prop.get_kind_display().lower()} in {prop.sector} "
                      f"matches your saved search: {prop.title}.\n\nLog in to see it.",
                      settings.DEFAULT_FROM_EMAIL, [s.user.email], fail_silently=True)
            s.last_alerted_at = timezone.now()
            s.save(update_fields=["last_alerted_at"])
            sent += 1
    return sent


def can_see_full(request):
    """Full listing detail needs an active, paid registration (SRS HOM-02)."""
    if not request.user.is_authenticated:
        return False
    if request.user.is_staff:
        return True
    return bool(request.profile and request.profile.is_paid_active)
