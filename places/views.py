from django.shortcuts import render

from .models import KINDS, Place

# Centre of Jolshiri Abashon, Rupganj (used when a browser does not share its location)
CENTRE = (23.8030, 90.5006)


def map_page(request):
    rank = {k: i for i, k in enumerate(KINDS)}
    places = sorted(Place.objects.filter(is_active=True).select_related("sector"),
                    key=lambda p: (rank.get(p.kind, 99), p.order, p.name))
    counts = {}
    for p in places:
        counts[p.kind] = counts.get(p.kind, 0) + 1
    kinds = [{"code": k, "label": v[0], "colour": v[1], "icon": v[2], "count": counts[k]} for k, v in KINDS.items()
             if counts.get(k)]
    data = [{"id": p.pk, "kind": p.kind, "name": p.label, "lat": float(p.lat), "lng": float(p.lng),
             "colour": p.meta["colour"], "type": str(p.meta["label"]), "sector": str(p.sector or ""),
             "address": p.address, "phone": p.phone, "hours": p.hours, "open24": p.open_24h, "note": p.note,
             "go": p.directions_url} for p in places]
    want = request.GET.get("kind", "")
    return render(request, "places/map.html", {"kinds": kinds, "places": places, "data": data, "centre": CENTRE,
                                                "want": want if want in KINDS else ""})
