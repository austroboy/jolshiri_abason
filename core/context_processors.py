from .models import Notice, SiteSetting


def platform(request):
    profile = getattr(request, "profile", None)
    notices = Notice.objects.filter(is_published=True)
    if profile:
        notices = notices.filter(audience__in=["all", profile.kind])
    else:
        notices = notices.filter(audience="all")
    return {
        "site": SiteSetting.load(),
        "active_profile": profile,
        "sidebar_notices": notices[:4],
        "footer_pages": _footer_pages(),
    }


def _footer_pages():
    from operations.models import Page
    return Page.objects.filter(is_published=True, in_footer=True).exclude(
        slug__in=["about", "how-it-works", "terms", "privacy"]).only("slug", "title")
