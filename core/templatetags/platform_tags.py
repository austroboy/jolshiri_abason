from django import template
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext_lazy as _

register = template.Library()

# Navigation per account type. "url" is a URL name; when the module is not
# installed yet the item shows as coming soon.
NAV = {
    "common_top": [("home", _("Home feed"), "core:home"), ("grid", _("Dashboard"), "accounts:dashboard"),
                   ("sparkle", _("Jolshiri One"), "assistant:page"), ("area", _("Calculators"), "core:tools"),
                   ("map", _("Map of Jolshiri"), "places:map")],
    "owner": [
        ("building", _("My properties"), "listings:my_properties"),
        ("search", _("Find property"), "listings:search"),
        ("megaphone", _("Buyer requests"), "listings:wanted_list"),
        ("hammer", _("Developer tenders"), "bidding:my_tenders"),
        ("sofa", _("Interior work"), "bidding:my_interior"),
        ("layers", _("Projects"), "bidding:projects"),
        ("calendar", _("Site visits"), "bidding:visits"),
        ("bed", _("Hosting"), "stays:host_dashboard"),
        ("inbox", _("My stays"), "stays:my_bookings"),
        ("wrench", _("Service requests"), "services:my_requests"),
        ("search", _("Services"), "services:directory"),
        ("shield", _("Staff supply board"), "services:staff_board"),
        ("qr", _("Gate passes"), "operations:passes"),
    ],
    "visitor": [
        ("search", _("Find property"), "listings:search"),
        ("heart", _("Saved"), "listings:saved"),
        ("megaphone", _("Buyer requests"), "listings:wanted_list"),
        ("layers", _("Compare"), "listings:compare"),
        ("calendar", _("Site visits"), "bidding:visits"),
        ("bed", _("Short stays"), "stays:search"),
        ("inbox", _("My bookings"), "stays:my_bookings"),
        ("wrench", _("Services"), "services:directory"),
        ("shield", _("Staff supply board"), "services:staff_board"),
    ],
    "developer": [
        ("hammer", _("Open tenders"), "bidding:tender_list"),
        ("file", _("My bids"), "bidding:my_bids"),
        ("layers", _("Projects"), "bidding:projects"),
        ("image", _("Portfolio"), "bidding:portfolio"),
    ],
    "service": [
        ("inbox", _("Requests"), "services:provider_requests"),
        ("wrench", _("My services"), "services:my_services"),
        ("calendar", _("Job calendar"), "services:jobs"),
        ("file", _("Contracts"), "services:provider_contracts"),
        ("shield", _("Staff supply board"), "services:staff_board"),
    ],
    "common_bottom": [
        ("chat", _("Messages"), "messaging:inbox"),
        ("wallet", _("Payments"), "payments:history"),
        ("shield", _("Documents"), "verification:mine"),
        ("help", _("Help and support"), "operations:support"),
        ("settings", _("Settings"), "accounts:settings"),
    ],
}


def _resolve(name):
    try:
        return reverse(name)
    except NoReverseMatch:
        return None


@register.simple_tag(takes_context=True)
def nav_items(context):
    request = context["request"]
    profile = getattr(request, "profile", None)
    groups = NAV["common_top"] + (NAV.get(profile.kind, []) if profile else []) + NAV["common_bottom"]
    items = []
    for icon, label, name in groups:
        url = _resolve(name)
        items.append({"icon": icon, "label": label, "url": url,
                      "active": bool(url) and request.path == url})
    return items


@register.simple_tag
def url_or_none(name, *args):
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        return ""


@register.filter
def taka(value):
    """Format a number in Bangladeshi style: 12,34,567."""
    try:
        n = round(float(value))
    except (TypeError, ValueError):
        return value
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if n < 0 else "") + s


@register.filter
def lakh_crore(value):
    """Short Bangladeshi price: 85 lakh, 1.25 crore."""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return ""
    if n >= 1e7:
        return f"{n / 1e7:.2f}".rstrip("0").rstrip(".") + " crore"
    if n >= 1e5:
        return f"{n / 1e5:.1f}".rstrip("0").rstrip(".") + " lakh"
    return taka(n)


@register.simple_tag
def query_with(params, **kwargs):
    """Rebuild a query string, replacing some keys."""
    from django.http import QueryDict
    q = QueryDict(params, mutable=True) if isinstance(params, str) else params.copy()
    for k, v in kwargs.items():
        q[k] = v
    return q.urlencode()


@register.filter
def chat_time(value):
    from django.utils import timezone
    if not value:
        return ""
    local = timezone.localtime(value)
    today = timezone.localdate()
    if local.date() == today:
        return local.strftime("%-I:%M %p").lower()
    if (today - local.date()).days == 1:
        return _("Yesterday")
    if (today - local.date()).days < 7:
        return local.strftime("%a")
    return local.strftime("%-d %b")


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def money(value):
    """Two decimals with Bangladeshi grouping: 12,34,567.50"""
    from decimal import Decimal, InvalidOperation
    try:
        d = Decimal(value).quantize(Decimal("0.01"))
    except (TypeError, ValueError, InvalidOperation):
        return value
    whole, frac = f"{abs(d):.2f}".split(".")
    return ("-" if d < 0 else "") + taka(int(whole)).lstrip("-") + "." + frac
