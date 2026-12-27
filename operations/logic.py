"""Business rules for support, disputes, moderation, gate passes and site content."""
import html
import re
from datetime import timedelta
from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_noop

from accounts.models import Profile, User
from core.notify import notify

from . import audit
from .models import AuditLog, ContentReport, GateLog, GatePass, Ticket, TicketMessage


class OpsError(Exception):
    pass


def staff_with(perm):
    app, code = perm.split(".")
    return User.objects.filter(is_active=True, is_staff=True).filter(
        Q(is_superuser=True) | Q(user_permissions__codename=code, user_permissions__content_type__app_label=app)
        | Q(groups__permissions__codename=code, groups__permissions__content_type__app_label=app)).distinct()


# ------------------------------------------------------------------ disputes: what a member can dispute

def disputable(profile):
    """Items this member took part in: [(key, label, other party, payment, url)]."""
    from bidding.models import Project
    from services.models import ServiceRequest
    from stays.models import Booking
    out = []
    for b in Booking.objects.filter(Q(guest=profile) | Q(listing__host=profile)).exclude(status__in=["held", "expired"])\
            .select_related("listing__host", "guest", "payment").order_by("-check_in")[:20]:
        other = b.listing.host if b.guest_id == profile.pk else b.guest
        out.append((f"stays.booking:{b.pk}", f"Stay {b.code} · {b.listing.title} ({b.check_in:%d %b %Y})", other,
                    b.payment, reverse("stays:booking", args=[b.pk])))
    for r in ServiceRequest.objects.filter(Q(owner=profile) | Q(chosen=profile)).filter(chosen__isnull=False)\
            .select_related("owner", "chosen", "payment").order_by("-created_at")[:20]:
        other = r.chosen if r.owner_id == profile.pk else r.owner
        out.append((f"services.servicerequest:{r.pk}", f"Service job: {r.title} ({r.created_at:%d %b %Y})", other,
                    r.payment, reverse("services:request", args=[r.pk])))
    for p in Project.objects.filter(Q(owner=profile) | Q(developer=profile)).select_related("owner", "developer")[:20]:
        other = p.developer if p.owner_id == profile.pk else p.owner
        out.append((f"bidding.project:{p.pk}", f"Project: {p.title}", other, None,
                    reverse("bidding:project", args=[p.pk])))
    return out


# ------------------------------------------------------------------ tickets

@transaction.atomic
def open_ticket(profile, *, kind, category, subject, body, priority="normal", related_key="", amount=None,
                attachment=None):
    t = Ticket(kind=kind, category=category, subject=subject, raised_by=profile, priority=priority, amount_claimed=amount)
    if kind == Ticket.Kind.DISPUTE:
        match = {k: (lbl, other, pay, url) for k, lbl, other, pay, url in disputable(profile)}.get(related_key)
        if not match:
            raise OpsError("Choose the booking, job or project the dispute is about.")
        label, other, payment, url = match
        app_model, pk = related_key.split(":")
        t.related_type = ContentType.objects.get_by_natural_key(*app_model.split("."))
        t.related_id, t.related_label, t.related_url, t.against, t.payment = int(pk), label, url, other, payment
        if t.priority == "low":
            t.priority = "normal"
    t.save()
    TicketMessage.objects.create(ticket=t, author=profile.user, body=body, attachment=attachment or "")
    url = t.get_absolute_url()
    notify(profile, f"We received your {t.get_kind_display().lower()} {t.number}",
           f"\"{t.subject}\". We will answer by {timezone.localtime(t.due_at):%d %b, %I:%M %p}.", url)
    if t.against:
        notify(t.against, f"A dispute was raised with you: {t.number}",
               f"{profile.display_name} raised a dispute about {t.related_label}. You can give your side of the story "
               f"in the case.", url)
    return t


def can_see(user, t):
    if user.has_perm("operations.handle_ticket") or (t.kind == "dispute" and user.has_perm("operations.decide_dispute")):
        return "staff"
    if t.raised_by.user_id == user.pk:
        return "raiser"
    if t.against and t.against.user_id == user.pk:
        return "other"
    return None


@transaction.atomic
def reply(t, user, body, *, internal=False, attachment=None):
    role = can_see(user, t)
    if not role:
        raise OpsError("Not allowed.")
    if t.status == Ticket.Status.CLOSED:
        raise OpsError("This case is closed. Open a new one if you need more help.")
    staff = role == "staff"
    TicketMessage.objects.create(ticket=t, author=user, from_staff=staff, internal=internal and staff, body=body,
                                 attachment=attachment or "")
    if internal and staff:
        return
    url = t.get_absolute_url()
    if staff:
        if not t.first_response_at:
            t.first_response_at = timezone.now()
        if t.status in ("open", "in_progress", "resolved"):
            t.status = Ticket.Status.WAITING
        if not t.assigned_to_id:
            t.assigned_to = user
        t.save()
        for p in filter(None, [t.raised_by, t.against]):
            notify(p, f"New reply on {t.number}", body[:300], url)
    else:
        t.status = Ticket.Status.OPEN if t.status in ("waiting", "resolved") else t.status
        t.save()
        if t.assigned_to:
            notify(t.assigned_to, f"Member replied on {t.number}", body[:300], url)
        if role == "other" and t.raised_by:
            notify(t.raised_by, f"The other party replied on {t.number}", body[:300], url)
        if role == "raiser" and t.against:
            notify(t.against, f"New message on {t.number}", body[:300], url)


def assign(t, staff_user, by):
    t.assigned_to = staff_user
    if t.status == Ticket.Status.OPEN:
        t.status = Ticket.Status.IN_PROGRESS
    t.save()
    if staff_user and staff_user != by:
        notify(staff_user, f"Assigned to you: {t.number}", t.subject, t.get_absolute_url())


@transaction.atomic
def resolve(t, user, resolution, refund=Decimal("0")):
    if t.kind == "dispute" and not user.has_perm("operations.decide_dispute"):
        raise OpsError("Only a dispute officer can decide a dispute.")
    if not resolution.strip():
        raise OpsError("Write the decision or answer.")
    refund = Decimal(refund or 0)
    if refund > 0:
        from payments import services as pay
        if not t.payment:
            raise OpsError("There is no payment linked to this case to refund.")
        if refund > pay.refundable_amount(t.payment):
            raise OpsError("The refund is more than what can still be refunded on this payment.")
        transaction.on_commit(lambda: pay.issue_refund(t.payment, refund, f"Decision on {t.number}", user))
        t.refund_amount = refund
    t.resolution, t.status, t.resolved_at, t.resolved_by = resolution, Ticket.Status.RESOLVED, timezone.now(), user
    t.save()
    TicketMessage.objects.create(ticket=t, author=user, from_staff=True, body=f"Decision: {resolution}"
                                 + (f"\nRefund: BDT {refund}" if refund else ""))
    for p in filter(None, [t.raised_by, t.against]):
        notify(p, f"{t.number} has been {'decided' if t.kind == 'dispute' else 'resolved'}", resolution[:400],
               t.get_absolute_url())


def close(t, user, rating=None):
    if t.status != Ticket.Status.RESOLVED and not user.has_perm("operations.handle_ticket"):
        raise OpsError("Only a resolved case can be closed.")
    t.status = Ticket.Status.CLOSED
    if rating:
        t.satisfaction = max(1, min(5, int(rating)))
    t.save()


def close_stale(days=7):
    """Resolved cases with no reply for a week are closed."""
    cut = timezone.now() - timedelta(days=days)
    return Ticket.objects.filter(status="resolved", resolved_at__lt=cut).update(status="closed")


# ------------------------------------------------------------------ moderation

def _stay_review_url(o):
    return reverse("stays:detail", args=[o.booking.listing_id])


TARGETS = {
    "listings.property": {"owner": lambda o: o.owner, "label": lambda o: o.title,
                          "url": lambda o: reverse("listings:detail", args=[o.pk])},
    "stays.staylisting": {"owner": lambda o: o.host, "label": lambda o: f"Stay: {o.title}",
                          "url": lambda o: reverse("stays:detail", args=[o.pk])},
    "stays.stayreview": {"owner": lambda o: o.author, "label": lambda o: f"Stay review by {o.author.display_name}",
                         "url": _stay_review_url},
    "services.servicereview": {"owner": lambda o: o.author, "label": lambda o: f"Service review by {o.author.display_name}",
                               "url": lambda o: reverse("services:shop", args=[o.provider_id])},
    "accounts.profile": {"owner": lambda o: o, "label": lambda o: f"{o.get_kind_display()}: {o.company_name or o.display_name}",
                         "url": lambda o: reverse("services:shop", args=[o.pk]) if o.kind == "service" else ""},
}


def target_key(obj):
    return f"{obj._meta.app_label}.{obj._meta.model_name}"


def get_target(key, pk):
    if key not in TARGETS:
        raise OpsError("This cannot be reported.")
    ct = ContentType.objects.get_by_natural_key(*key.split("."))
    obj = ct.get_object_for_this_type(pk=pk)
    return ct, obj


def report(reporter, key, pk, reason, details=""):
    ct, obj = get_target(key, pk)
    spec = TARGETS[key]
    if spec["owner"](obj).user_id == reporter.user_id:
        raise OpsError("You cannot report your own content.")
    if ContentReport.objects.filter(reporter=reporter, target_type=ct, target_id=obj.pk, status="open").exists():
        raise OpsError("You have already reported this. Our team will look at it.")
    r = ContentReport.objects.create(reporter=reporter, target_type=ct, target_id=obj.pk, target_label=spec["label"](obj)[:200],
                                     target_url=spec["url"](obj), reason=reason, details=details)
    if ContentReport.objects.filter(target_type=ct, target_id=obj.pk, status="open").count() >= 3:
        for u in staff_with("operations.moderate_content")[:5]:
            notify(u, "Content reported several times", f"{r.target_label} now has 3 or more open reports.",
                   reverse("operations:moderation"))
    return r


def _hide(obj, key, hidden=True):
    if key == "listings.property":
        obj.status = "paused" if hidden else "published"
        obj.save(update_fields=["status"])
    elif key == "stays.staylisting":
        obj.status = "paused" if hidden else "active"
        obj.save(update_fields=["status"])
    elif key == "stays.stayreview":
        obj.hidden = hidden
        obj.save(update_fields=["hidden"])
        from stays.services import publish_reviews
        publish_reviews()
    elif key == "services.servicereview":
        obj.hidden = hidden
        obj.save(update_fields=["hidden"])
        from services.logic import refresh_rating
        refresh_rating(obj.provider)
    elif key == "accounts.profile":
        obj.status = Profile.Status.SUSPENDED if hidden else Profile.Status.ACTIVE
        obj.save(update_fields=["status"])


ACTIONS = {"dismiss": "No action needed", "warn": "Owner warned", "hide": "Hidden from the site",
           "suspend": "Account suspended"}


@transaction.atomic
def moderate(r, user, action, note=""):
    if action not in ACTIONS:
        raise OpsError("Unknown action.")
    key = f"{r.target_type.app_label}.{r.target_type.model}"
    obj = r.target
    reports = ContentReport.objects.filter(target_type=r.target_type, target_id=r.target_id, status="open")
    reporters = list(reports.select_related("reporter"))
    if obj is None:
        action = "dismiss"
    elif action != "dismiss":
        owner = TARGETS[key]["owner"](obj)
        reason = r.get_reason_display()
        if action == "hide":
            _hide(obj, key)
        elif action == "suspend":
            _hide(owner, "accounts.profile")
        notify(owner, {"warn": "A warning about your content", "hide": "Your content was hidden",
                       "suspend": "Your account has been suspended"}[action],
               f"{r.target_label}: reported for \"{reason}\". {note}".strip(), r.target_url)
    reports.update(status="dismissed" if action == "dismiss" else "actioned", action=ACTIONS[action], note=note[:255],
                   handled_by=user, handled_at=timezone.now())
    for rep in reporters:
        notify(rep.reporter, "Thank you for your report",
               f"We looked at \"{rep.target_label}\". Result: {ACTIONS[action].lower()}.")
    audit.record("moderate", model=key, object_id=r.target_id, object_repr=r.target_label, user=user,
                 changes={"action": [None, action], "note": [None, note]})


def set_review_hidden(obj, user, hidden):
    _hide(obj, target_key(obj), hidden)


# ------------------------------------------------------------------ gate

def find_pass(code):
    code = (code or "").strip().upper().replace(" ", "").replace("-", "")
    return GatePass.objects.select_related("host__user").filter(code=code).first(), code


def gate_check(code, guard, direction="in", gate=""):
    gp, clean = find_pass(code)
    if not gp:
        GateLog.objects.create(code_entered=clean[:20], direction=direction, allowed=False, reason="Unknown code",
                               gate=gate, guard=guard)
        return None, False, "Unknown code"
    if direction == "out":
        ok, reason = True, "Left"
    else:
        ok, reason = gp.verify()
        reason = str(reason)
    GateLog.objects.create(gate_pass=gp, code_entered=clean, direction=direction, allowed=ok, reason=reason,
                           gate=gate, guard=guard)
    if ok and direction == "in":
        notify(gp.host, f"{gp.guest_name} has arrived", f"Entered at {gate or 'the gate'} at "
               f"{timezone.localtime():%I:%M %p} with pass {gp.code}.")
    return gp, ok, reason


def qr_svg(text, size=180):
    from reportlab.graphics import renderSVG
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    w = QrCodeWidget(text)
    x1, y1, x2, y2 = w.getBounds()
    d = Drawing(size, size, transform=[size / (x2 - x1), 0, 0, size / (y2 - y1), 0, 0])
    d.add(w)
    svg = renderSVG.drawToString(d)
    svg = svg[svg.find("<svg"):]
    return mark_safe(svg)


# ------------------------------------------------------------------ content

def render_text(text):
    """A very small, safe markup: ## headings, - lists, **bold**, blank-line paragraphs."""
    out, items = [], []

    def inline(s):
        s = html.escape(s)
        return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)

    def flush():
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()

    para = []
    for line in (text or "").replace("\r", "").split("\n") + [""]:
        st = line.strip()
        if st.startswith("- "):
            if para:
                out.append(f"<p>{inline(' '.join(para))}</p>")
                para = []
            items.append(st[2:])
            continue
        flush()
        if st.startswith("## "):
            if para:
                out.append(f"<p>{inline(' '.join(para))}</p>")
                para = []
            out.append(f"<h3>{inline(st[3:])}</h3>")
        elif st.startswith("# "):
            out.append(f"<h2>{inline(st[2:])}</h2>")
        elif not st:
            if para:
                out.append(f"<p>{inline(' '.join(para))}</p>")
                para = []
        else:
            para.append(st)
    return mark_safe("\n".join(out))


def broadcast(subject, body, audience, by, url=""):
    qs = Profile.objects.filter(status__in=[Profile.Status.ACTIVE, Profile.Status.GRACE]).select_related("user")
    if audience != "all":
        qs = qs.filter(kind=audience)
    seen, n = set(), 0
    for p in qs:
        if p.user_id in seen:
            continue
        seen.add(p.user_id)
        notify(p, subject, body, url, broadcast=True)
        n += 1
    audit.record("broadcast", model="notifications.Notification", object_repr=subject, user=by,
                 changes={"audience": [None, audience], "people": [None, n]})
    return n


# ------------------------------------------------------------------ dashboard

def dashboard_stats():
    from bidding.models import Tender
    from listings.models import Property
    from payments.models import Payment
    from services.models import ServiceRequest
    from stays.models import Booking, Payout, StayListing
    from verification.models import VerificationRequest
    now = timezone.now()
    today = timezone.localdate()
    kinds = dict(Profile.Kind.choices)
    by_kind = {r["kind"]: r["n"] for r in Profile.objects.filter(status__in=["active", "grace"]).values("kind")
               .annotate(n=Count("id"))}
    members = [(kinds[k], by_kind.get(k, 0), k) for k in kinds]
    days = [today - timedelta(days=i) for i in range(29, -1, -1)]
    from django.db.models.functions import TruncDate
    joins = {r["d"]: r["n"] for r in User.objects.filter(date_joined__date__gte=days[0])
             .annotate(d=TruncDate("date_joined")).values("d").annotate(n=Count("id"))}
    pays = {}
    for p in Payment.objects.filter(status__in=["paid", "part_refunded", "refunded"], paid_at__date__gte=days[0]).only("paid_at", "amount"):
        d = timezone.localdate(p.paid_at)
        pays[d] = pays.get(d, 0) + float(p.amount)
    series = []
    for d in days:
        series.append({"d": d, "joins": joins.get(d, 0), "paid": pays.get(d, 0)})
    peak = max([s["paid"] for s in series] + [1])
    for s in series:
        s["pct"] = int(s["paid"] / peak * 100)
    queues = [
        (gettext_noop("Account verification"), VerificationRequest.objects.filter(status__in=["submitted", "in_review"]).count(),
         "verification:queue", "verification.decide_verification"),
        (gettext_noop("Listings to review"), Property.objects.filter(status="in_review").count(), "listings:review_queue",
         "listings.review_property"),
        (gettext_noop("Tenders to review"), Tender.objects.filter(status="in_review").count(), "bidding:review_queue", "bidding.review_tender"),
        (gettext_noop("Stays to approve"), StayListing.objects.filter(status="in_review").count(), "stays:staff_review", "stays.review_stay"),
        (gettext_noop("Payouts waiting"), Payout.objects.filter(status__in=["pending", "approved"]).count(), "stays:staff_payouts",
         "stays.manage_payouts"),
        (gettext_noop("Open support tickets"), Ticket.objects.filter(kind="support", status__in=Ticket.ACTIVE).count(),
         "operations:tickets", "operations.handle_ticket"),
        (gettext_noop("Open disputes"), Ticket.objects.filter(kind="dispute", status__in=Ticket.ACTIVE).count(), "operations:tickets",
         "operations.decide_dispute"),
        (gettext_noop("Reported content"), ContentReport.objects.filter(status="open").values("target_type", "target_id").distinct().count(),
         "operations:moderation", "operations.moderate_content"),
        (gettext_noop("Payments held for review"), Payment.objects.filter(status="risk_hold").count(), "accounting:dashboard",
         "accounting.view_finance"),
    ]
    return {
        "members": members, "members_total": sum(n for _l, n, _k in members),
        "new_7": User.objects.filter(date_joined__gte=now - timedelta(days=7)).count(),
        "new_30": User.objects.filter(date_joined__gte=now - timedelta(days=30)).count(),
        "listed": Property.objects.visible().count(), "stays_live": StayListing.objects.filter(status="active").count(),
        "guests_today": Booking.objects.filter(status__in=["confirmed", "checked_in"], check_in__lte=today,
                                              check_out__gt=today).count(),
        "jobs_open": ServiceRequest.objects.filter(status__in=["open", "quoted", "accepted", "on_the_way", "in_progress"]).count(),
        "tenders_open": Tender.objects.filter(status="open", closes_at__gt=now).count(),
        "gate_today": GateLog.objects.filter(at__date=today, direction="in", allowed=True).count(),
        "gate_denied": GateLog.objects.filter(at__date=today, allowed=False).count(),
        "overdue": Ticket.objects.filter(status__in=Ticket.ACTIVE, due_at__lt=now).count(),
        "paid_30": sum(s["paid"] for s in series), "series": series, "queues": queues,
        "audit": AuditLog.objects.select_related("actor")[:8],
    }
