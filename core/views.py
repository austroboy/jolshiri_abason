from django.shortcuts import redirect, render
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
    if context["is_guest"]:
        from accounts.models import Profile
        from bidding.models import Tender
        from django.utils import timezone
        from stays.models import StayListing
        context["facts"] = {
            "listed": Property.objects.visible().count(),
            "stays": StayListing.objects.filter(status="active").count(),
            "tenders": Tender.objects.filter(status="open", closes_at__gt=timezone.now()).count(),
            "shops": Profile.objects.filter(kind="service", status__in=["active", "grace"]).count(),
        }
    return render(request, "core/home.html", context)


class StaticPage(TemplateView):
    """Shows the page written in the content desk if there is one; otherwise the built-in text."""

    slug = None

    def get(self, request, *args, **kwargs):
        from operations.logic import render_text
        from operations.models import Page
        p = Page.objects.filter(slug=self.slug, is_published=True).first() if self.slug else None
        if p:
            return render(request, "operations/page.html", {"p": p, "html": render_text(p.body)})
        return super().get(request, *args, **kwargs)


def dashboard(request):
    """Send the user to the dashboard of the active profile."""
    if not request.user.is_authenticated:
        return redirect("accounts:login")
    profile = getattr(request, "profile", None)
    if not profile:
        return redirect("accounts:choose_profile")
    return redirect("accounts:dashboard")
