from django.shortcuts import redirect, render
from django.utils.translation import gettext_noop

TAGLINE = gettext_noop("Property, developers, stays and services for Jolshiri Abashon")  # default site tagline
from django.views.generic import TemplateView


def home(request):
    """Public home page and member feed.

    Guests see basic cards of the day's posts; any click into detail asks for
    registration. Listings arrive in part 3; until then the feed shows an
    empty state.
    """
    if request.user.is_authenticated and not getattr(request, "profile", None):
        return redirect("accounts:choose_profile")
    from listings.models import Property

    qs = Property.objects.visible().select_related("sector", "owner__user").prefetch_related("photos")
    kind = request.GET.get("type", "")
    if kind in Property.Kind.values:
        qs = qs.filter(kind=kind)
    elif kind:
        qs = qs.none()  # stays arrive in part 6; tenders are listed below
    if request.user.is_authenticated and getattr(request, "profile", None):
        if request.profile.kind == "developer" and not kind:
            qs = qs.order_by("-for_developer", "-published_at")
    saved_ids = set()
    if request.user.is_authenticated:
        saved_ids = set(request.user.saved_properties.values_list("property_id", flat=True))
    stays = []
    if kind == "stay":
        from stays.models import StayListing
        stays = StayListing.objects.filter(status="active", property__sector__stays_enabled=True)\
            .select_related("property__sector").prefetch_related("photos", "property__photos")[:24]
    tenders = []
    if kind == "tender":
        from bidding.models import Tender
        from django.utils import timezone
        tenders = Tender.objects.filter(status="open", closes_at__gt=timezone.now(), invite_only=False)\
            .select_related("property__sector").prefetch_related("property__photos")[:20]
    context = {"stays": stays, "tenders": tenders, "feed": qs[:20], "is_guest": not request.user.is_authenticated, "kind": kind, "saved_ids": saved_ids}
    if context["is_guest"] or not kind:
        context.update(showcase_context(request))
    return render(request, "core/home.html", context)


def showcase_context(request):
    """Everything the landing page and the member home show besides the feed."""
    from django.db.models import Count, Q
    from django.utils import timezone

    from accounts.models import Profile
    from bidding.models import Tender
    from core.models import Sector
    from listings.models import Property, WantedPost
    from operations.models import Page
    from stays.models import StayListing

    now = timezone.now()
    visible = Property.objects.visible()
    stays = StayListing.objects.filter(status="active", property__sector__stays_enabled=True)\
        .select_related("property__sector").prefetch_related("photos", "property__photos")
    tenders = Tender.objects.filter(status="open", closes_at__gt=now, invite_only=False)\
        .select_related("property__sector").prefetch_related("property__photos").annotate(n_bids=Count("bids"))
    shops = Profile.objects.filter(kind="service", status__in=["active", "grace"])\
        .select_related("provider_info", "user").prefetch_related("offerings__category")
    sectors = Sector.objects.annotate(n=Count("property", filter=Q(property__in=visible))).filter(n__gt=0).order_by("-n", "order")
    from pathlib import Path

    from django.conf import settings
    from django.templatetags.static import static
    hero = {}
    for slot, fallback in (("main", "img/hero-dusk.jpg"), ("side", "img/hero-living.jpg"), ("third", "")):
        f = Path(settings.MEDIA_ROOT) / "site" / f"hero-{slot}.jpg"
        hero[slot] = f"{settings.MEDIA_URL}site/hero-{slot}.jpg?v={int(f.stat().st_mtime)}" if f.exists() else (
            static(fallback) if fallback else "")
    top_stay = stays.filter(rating__isnull=False).order_by("-rating", "-review_count").first()
    top_shops = list(shops.order_by("-provider_info__jobs_done", "pk")[:4])
    from services.logic import decorate
    decorate(top_shops)
    return {
        "facts": {
            "listed": visible.count(),
            "stays": stays.count(),
            "tenders": tenders.count(),
            "shops": shops.count(),
            "members": Profile.objects.filter(status__in=["active", "grace"]).count(),
        },
        "featured": visible.select_related("sector", "owner__user").prefetch_related("photos")
                            .order_by("-is_featured", "-published_at")[:6],
        "wanted": WantedPost.objects.filter(status="open", expires_on__gte=timezone.localdate())
                            .select_related("sector", "author__user")[:6],
        "guides": Page.objects.filter(slug__startswith="guide-", is_published=True).order_by("order"),
        "top_stays": sorted(stays[:24], key=lambda s: (-(s.rating or 0), -s.review_count))[:4],
        "open_tenders": tenders.order_by("closes_at")[:3],
        "top_shops": top_shops,
        "hero": hero,
        "hero_stay": top_stay,
        "sector_counts": sectors[:6],
        "kind_counts": {k: visible.filter(kind=k).count() for k in ("plot", "building", "flat")},
        "all_sectors": Sector.objects.filter(is_active=True).order_by("order"),
    }


def tools(request):
    from operations.models import Page
    from core import guides
    if not Page.objects.filter(slug__startswith="guide-").exists():
        guides.install()
    return render(request, "core/tools.html", {"guides": Page.objects.filter(slug__startswith="guide-", is_published=True)
                                               .order_by("order")})


class StaticPage(TemplateView):
    """Shows the page written in the content desk if there is one; otherwise the built-in text."""

    slug = None

    def get(self, request, *args, **kwargs):
        from operations.logic import render_text
        from operations.models import Page
        p = Page.objects.filter(slug=self.slug, is_published=True).first() if self.slug else None
        if p:
            return render(request, "operations/page.html", {"p": p, "html": render_text(p.l_body)})
        return super().get(request, *args, **kwargs)


def dashboard(request):
    """Send the user to the dashboard of the active profile."""
    if not request.user.is_authenticated:
        return redirect("accounts:login")
    profile = getattr(request, "profile", None)
    if not profile:
        return redirect("accounts:choose_profile")
    return redirect("accounts:dashboard")
