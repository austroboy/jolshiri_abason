import csv
import mimetypes
from datetime import datetime, time, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.decorators import profile_required
from accounts.models import User
from core.models import Notice
from core.staff import staff_required
from services.models import ServiceReview
from stays.models import StayReview

from . import logic
from .forms import (BroadcastForm, FAQForm, GatePassForm, NoticeForm, PageForm, ReplyForm, ReportForm, TicketForm)
from .logic import OpsError
from .models import FAQ, AuditLog, ContentReport, GateLog, GatePass, Page, Ticket, TicketMessage


def ops_staff(user):
    return user.is_staff and (user.is_superuser or user.has_perm("operations.view_ops_dashboard"))


# ------------------------------------------------------------------ public: help and pages

def help_center(request):
    aud = getattr(getattr(request, "profile", None), "kind", None)
    faqs = FAQ.objects.filter(is_published=True)
    if aud:
        faqs = faqs.filter(audience__in=["all", aud])
    q = request.GET.get("q", "").strip()
    if q:
        faqs = faqs.filter(Q(question__icontains=q) | Q(answer__icontains=q))
    return render(request, "operations/help.html", {"faqs": faqs, "q": q,
                                                    "pages": Page.objects.filter(is_published=True)})


def page(request, slug):
    p = get_object_or_404(Page, slug=slug, is_published=True)
    return render(request, "operations/page.html", {"p": p, "html": logic.render_text(p.l_body)})


# ------------------------------------------------------------------ member: support and disputes

@profile_required()
def support(request):
    me = request.profile
    qs = Ticket.objects.filter(Q(raised_by__user=request.user) | Q(against__user=request.user)).select_related("raised_by", "against")
    return render(request, "operations/support.html", {"tickets": qs, "me": me})


@profile_required()
def ticket_new(request):
    kind = "dispute" if request.GET.get("kind") == "dispute" or request.POST.get("kind") == "dispute" else "support"
    items = logic.disputable(request.profile) if kind == "dispute" else []
    initial = {}
    if request.GET.get("related"):
        initial["related"] = request.GET["related"]
    if request.GET.get("category") in Ticket.Category.values:
        initial["category"] = request.GET["category"]
    form = TicketForm(request.POST or None, request.FILES or None, kind=kind, items=items, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            t = logic.open_ticket(request.profile, kind=kind, category=d["category"], subject=d["subject"], body=d["body"],
                                  priority=d.get("priority", "normal"), related_key=d.get("related", ""),
                                  amount=d.get("amount"), attachment=d.get("attachment"))
            messages.success(request, _("Sent. Your case number is %(n)s.") % {"n": t.number})
            return redirect(t)
        except OpsError as exc:
            messages.error(request, str(exc))
    return render(request, "operations/ticket_new.html", {"form": form, "kind": kind, "items": items})


@login_required
def ticket(request, pk):
    t = get_object_or_404(Ticket.objects.select_related("raised_by__user", "against__user", "assigned_to", "payment"), pk=pk)
    role = logic.can_see(request.user, t)
    if not role:
        raise Http404
    staff = role == "staff"
    form = ReplyForm(request.POST or None, request.FILES or None, staff=staff)
    if request.method == "POST":
        act = request.POST.get("action", "reply")
        try:
            if act == "reply" and form.is_valid():
                logic.reply(t, request.user, form.cleaned_data["body"], internal=form.cleaned_data.get("internal", False),
                            attachment=form.cleaned_data.get("attachment"))
                messages.success(request, _("Sent."))
            elif act == "assign" and staff:
                u = User.objects.filter(pk=request.POST.get("user"), is_staff=True).first()
                logic.assign(t, u, request.user)
            elif act == "priority" and staff and request.POST.get("priority") in Ticket.Priority.values:
                t.priority = request.POST["priority"]
                t.save()
            elif act == "resolve" and staff:
                logic.resolve(t, request.user, request.POST.get("resolution", ""), request.POST.get("refund") or 0)
                messages.success(request, _("Resolved and both sides told."))
            elif act == "close":
                logic.close(t, request.user, request.POST.get("rating"))
                messages.success(request, _("Closed. Thank you."))
            elif act != "reply":
                raise PermissionDenied
            else:
                return render(request, "operations/ticket.html", _ticket_ctx(request, t, role, form))
        except OpsError as exc:
            messages.error(request, str(exc))
        return redirect(t)
    return render(request, "operations/ticket.html", _ticket_ctx(request, t, role, form))


def _ticket_ctx(request, t, role, form):
    staff = role == "staff"
    msgs = t.messages.select_related("author")
    if not staff:
        msgs = msgs.filter(internal=False)
    ctx = {"t": t, "role": role, "staff": staff, "msgs": msgs, "form": form, "base": "staff/_base.html" if staff and not
           getattr(request, "profile", None) else "base.html"}
    if staff:
        from payments import services as pay
        ctx["priorities"] = Ticket.Priority.choices
        ctx["agents"] = logic.staff_with("operations.handle_ticket")
        ctx["refundable"] = pay.refundable_amount(t.payment) if t.payment and t.payment.status in ("paid", "part_refunded") else 0
        ctx["history"] = Ticket.objects.filter(raised_by=t.raised_by).exclude(pk=t.pk)[:5]
    return ctx


@login_required
def ticket_file(request, pk):
    m = get_object_or_404(TicketMessage, pk=pk)
    role = logic.can_see(request.user, m.ticket)
    if not role or not m.attachment or (m.internal and role != "staff"):
        raise Http404
    ctype = mimetypes.guess_type(m.attachment.name)[0] or "application/octet-stream"
    return FileResponse(m.attachment.open("rb"), content_type=ctype)


# ------------------------------------------------------------------ member: reporting content

@profile_required()
def report(request, key, pk):
    try:
        _ct, obj = logic.get_target(key, pk)
    except (OpsError, Exception):
        raise Http404
    spec = logic.TARGETS[key]
    form = ReportForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            logic.report(request.profile, key, pk, form.cleaned_data["reason"], form.cleaned_data["details"])
            messages.success(request, _("Thank you. Our team will look at it and tell you the result."))
        except OpsError as exc:
            messages.info(request, str(exc))
        return redirect(spec["url"](obj) or "core:home")
    return render(request, "operations/report.html", {"form": form, "label": spec["label"](obj), "back": spec["url"](obj)})


# ------------------------------------------------------------------ member: gate passes

@profile_required("owner")
def passes(request):
    me = request.profile
    form = GatePassForm(request.POST or None, initial={"destination": f"{me.sector}".strip()})
    if request.method == "POST":
        if not me.is_paid_active:
            messages.error(request, _("Your registration must be active to make gate passes."))
        elif form.is_valid():
            gp = form.save(commit=False)
            d, days = form.cleaned_data["date"], form.cleaned_data["days"]
            gp.host = me
            gp.valid_from = timezone.make_aware(datetime.combine(d, time(6, 0)))
            gp.valid_until = timezone.make_aware(datetime.combine(d + timedelta(days=days - 1), time(23, 0)))
            gp.save()
            messages.success(request, _("Pass %(c)s is ready. Send the link to your guest.") % {"c": gp.code})
            return redirect("operations:pass_detail", gp.pk)
    now = timezone.now()
    mine = GatePass.objects.filter(host=me)
    return render(request, "operations/passes.html", {
        "form": form, "upcoming": mine.filter(valid_until__gte=now, cancelled=False).order_by("valid_from"),
        "past": mine.filter(Q(valid_until__lt=now) | Q(cancelled=True)).order_by("-valid_from")[:20]})


@profile_required("owner")
def pass_detail(request, pk):
    gp = get_object_or_404(GatePass, pk=pk, host=request.profile)
    if request.method == "POST" and request.POST.get("action") == "cancel":
        gp.cancelled = True
        gp.save()
        messages.success(request, _("Pass cancelled."))
        return redirect("operations:passes")
    share = request.build_absolute_uri(gp.get_absolute_url())
    return render(request, "operations/pass_detail.html", {"gp": gp, "share": share, "logs": gp.logs.all()[:20],
                                                           "qr": logic.qr_svg(_check_url(request, gp))})


def _check_url(request, gp):
    return request.build_absolute_uri(reverse("operations:gate_check", args=[gp.code]))


def pass_public(request, token):
    """The guest's copy: no login, shown at the gate."""
    gp = get_object_or_404(GatePass.objects.select_related("host"), token=token)
    return render(request, "operations/pass_public.html", {"gp": gp, "qr": logic.qr_svg(_check_url(request, gp))})


# ------------------------------------------------------------------ gate desk

@staff_required("operations.check_gate_pass")
def gate_desk(request, code=None):
    gate = request.session.get("gate_name", "Gate 1")
    result = None
    if request.method == "POST":
        if request.POST.get("gate"):
            request.session["gate_name"] = gate = request.POST["gate"][:40]
        code = request.POST.get("code", "")
        if code:
            gp, ok, reason = logic.gate_check(code, request.user, request.POST.get("direction", "in"), gate)
            result = {"gp": gp, "ok": ok, "reason": reason, "direction": request.POST.get("direction", "in"), "code": code}
    elif code:
        gp, _clean = logic.find_pass(code)
        if gp:
            ok, reason = gp.verify()
            result = {"gp": gp, "ok": ok, "reason": reason, "preview": True, "code": gp.code}
        else:
            result = {"gp": None, "ok": False, "reason": _("Unknown code"), "preview": True, "code": code}
    today = timezone.localdate()
    start = timezone.make_aware(datetime.combine(today, time.min))
    expected = GatePass.objects.filter(cancelled=False, valid_from__lt=start + timedelta(days=1), valid_until__gte=start)\
        .select_related("host").order_by("valid_from")[:30]
    return render(request, "operations/gate_desk.html", {
        "result": result, "gate": gate, "logs": GateLog.objects.filter(at__gte=start).select_related("gate_pass")[:40],
        "expected": expected, "inside": sum(1 for g in expected if g.inside)})


# ------------------------------------------------------------------ staff: dashboard

@staff_required()
def dashboard(request):
    if not ops_staff(request.user):
        raise PermissionDenied
    stats = logic.dashboard_stats()
    stats["queues"] = [q for q in stats["queues"] if request.user.has_perm(q[3])]
    return render(request, "operations/dashboard.html", {"s": stats})


@staff_required()
def broadcast(request):
    if not ops_staff(request.user):
        raise PermissionDenied
    form = BroadcastForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        n = logic.broadcast(d["subject"], d["body"], d["audience"], request.user, d["url"])
        if d["also_notice"]:
            Notice.objects.create(title=d["subject"], body=d["body"], audience=d["audience"])
        messages.success(request, _("Sent to %(n)s people.") % {"n": n})
        return redirect("operations:broadcast")
    recent = AuditLog.objects.filter(action="broadcast")[:10]
    return render(request, "operations/broadcast.html", {"form": form, "recent": recent})


# ------------------------------------------------------------------ staff: tickets

@staff_required()
def tickets(request):
    u = request.user
    if not (u.has_perm("operations.handle_ticket") or u.has_perm("operations.decide_dispute")):
        raise PermissionDenied
    qs = Ticket.objects.select_related("raised_by", "against", "assigned_to")
    if not u.has_perm("operations.handle_ticket"):
        qs = qs.filter(kind="dispute")
    f = {k: request.GET.get(k, "") for k in ("kind", "status", "view", "q")}
    if f["kind"] in Ticket.Kind.values:
        qs = qs.filter(kind=f["kind"])
    if f["status"] == "closed":
        qs = qs.filter(status__in=["resolved", "closed"])
    else:
        qs = qs.filter(status__in=Ticket.ACTIVE)
    if f["view"] == "mine":
        qs = qs.filter(assigned_to=u)
    elif f["view"] == "unassigned":
        qs = qs.filter(assigned_to__isnull=True)
    elif f["view"] == "overdue":
        qs = qs.filter(due_at__lt=timezone.now())
    if f["q"]:
        qs = qs.filter(Q(number__icontains=f["q"]) | Q(subject__icontains=f["q"]) | Q(raised_by__display_name__icontains=f["q"]))
    qs = qs.order_by("due_at") if f["status"] != "closed" else qs.order_by("-resolved_at")
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    base = Ticket.objects.filter(status__in=Ticket.ACTIVE)
    counts = {"all": base.count(), "mine": base.filter(assigned_to=u).count(),
              "unassigned": base.filter(assigned_to__isnull=True).count(),
              "overdue": base.filter(due_at__lt=timezone.now()).count()}
    return render(request, "operations/tickets.html", {"page": page, "f": f, "counts": counts})


# ------------------------------------------------------------------ staff: moderation and reviews

@staff_required("operations.moderate_content")
def moderation(request):
    if request.method == "POST":
        r = get_object_or_404(ContentReport, pk=request.POST.get("report"))
        try:
            logic.moderate(r, request.user, request.POST.get("action"), request.POST.get("note", "").strip())
            messages.success(request, _("Done. The owner and the reporters have been told."))
        except OpsError as exc:
            messages.error(request, str(exc))
        return redirect("operations:moderation")
    show = request.GET.get("show", "open")
    qs = ContentReport.objects.select_related("reporter", "target_type", "handled_by")
    if show == "open":
        groups = {}
        for r in qs.filter(status="open").order_by("created_at"):
            groups.setdefault((r.target_type_id, r.target_id), []).append(r)
        items = sorted(groups.values(), key=lambda rs: -len(rs))
    else:
        items = [[r] for r in qs.exclude(status="open")[:60]]
    return render(request, "operations/moderation.html", {"items": items, "show": show, "actions": logic.ACTIONS})


@staff_required("operations.moderate_content")
def reviews(request):
    if request.method == "POST":
        model = {"stay": StayReview, "service": ServiceReview}.get(request.POST.get("type"))
        if model:
            obj = get_object_or_404(model, pk=request.POST.get("pk"))
            logic.set_review_hidden(obj, request.user, request.POST.get("action") == "hide")
            messages.success(request, _("Updated."))
        return redirect(request.get_full_path())
    which = request.GET.get("which", "all")
    low = request.GET.get("low") == "1"
    stay = StayReview.objects.select_related("author", "booking__listing")
    svc = ServiceReview.objects.select_related("author", "provider", "request")
    if low:
        stay, svc = stay.filter(overall__lte=2), svc.filter(overall__lte=2)
    if request.GET.get("hidden") == "1":
        stay, svc = stay.filter(hidden=True), svc.filter(hidden=True)
    rows = []
    if which in ("all", "stay"):
        rows += [{"type": "stay", "r": r, "about": r.booking.listing.title if r.about_host else f"Guest of {r.booking.code}",
                  "url": reverse("stays:detail", args=[r.booking.listing_id])} for r in stay[:100]]
    if which in ("all", "service"):
        rows += [{"type": "service", "r": r, "about": r.provider.company_name or r.provider.display_name,
                  "url": reverse("services:shop", args=[r.provider_id])} for r in svc[:100]]
    rows.sort(key=lambda x: x["r"].created_at, reverse=True)
    reported = set()
    for r in ContentReport.objects.filter(status="open", target_type__model__in=["stayreview", "servicereview"]):
        reported.add((r.target_type.model, r.target_id))
    for row in rows:
        row["reported"] = (row["type"] + "review", row["r"].pk) in reported
    return render(request, "operations/reviews.html", {"rows": rows, "which": which, "low": low})


# ------------------------------------------------------------------ staff: audit

@staff_required("operations.view_audit")
def audit_log(request):
    qs = AuditLog.objects.select_related("actor")
    f = {k: request.GET.get(k, "").strip() for k in ("q", "action", "model", "from", "to")}
    if f["q"]:
        qs = qs.filter(Q(actor_label__icontains=f["q"]) | Q(object_repr__icontains=f["q"]) | Q(ip__icontains=f["q"]))
    if f["action"]:
        qs = qs.filter(action=f["action"])
    if f["model"]:
        qs = qs.filter(model=f["model"])
    if parse_date(f["from"]):
        qs = qs.filter(at__date__gte=parse_date(f["from"]))
    if parse_date(f["to"]):
        qs = qs.filter(at__date__lte=parse_date(f["to"]))
    if request.GET.get("format") == "csv":
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="audit-log.csv"'
        resp.write("\ufeff")
        w = csv.writer(resp)
        w.writerow(["Time", "Who", "Action", "Record", "ID", "Description", "Changes", "IP", "Page"])
        for a in qs[:20000]:
            w.writerow([timezone.localtime(a.at).strftime("%Y-%m-%d %H:%M:%S"), a.actor_label, a.action, a.model,
                        a.object_id, a.object_repr, a.changes, a.ip or "", a.path])
        return resp
    page = Paginator(qs, 40).get_page(request.GET.get("page"))
    return render(request, "operations/audit.html", {
        "page": page, "f": f, "actions": AuditLog.objects.values_list("action", flat=True).distinct().order_by("action"),
        "models": AuditLog.objects.exclude(model="").values_list("model", flat=True).distinct().order_by("model")})


# ------------------------------------------------------------------ staff: content

@staff_required("operations.edit_content")
def content(request):
    return render(request, "operations/content.html", {"pages": Page.objects.all(), "faqs": FAQ.objects.all(),
                                                       "notices": Notice.objects.all()[:30]})


def _edit(request, model, form_cls, pk, title):
    obj = get_object_or_404(model, pk=pk) if pk else None
    form = form_cls(request.POST or None, instance=obj)
    if request.method == "POST":
        if request.POST.get("action") == "delete" and obj:
            obj.delete()
            messages.success(request, _("Deleted."))
            return redirect("operations:content")
        if form.is_valid():
            o = form.save(commit=False)
            if hasattr(o, "updated_by"):
                o.updated_by = request.user
            o.save()
            messages.success(request, _("Saved."))
            return redirect("operations:content")
    preview = logic.render_text(obj.body) if isinstance(obj, Page) else None
    return render(request, "operations/content_edit.html", {"form": form, "obj": obj, "title": title, "preview": preview})


@staff_required("operations.edit_content")
def page_edit(request, pk=None):
    return _edit(request, Page, PageForm, pk, _("Page"))


@staff_required("operations.edit_content")
def faq_edit(request, pk=None):
    return _edit(request, FAQ, FAQForm, pk, _("Help question"))


@staff_required("operations.edit_content")
def notice_edit(request, pk=None):
    return _edit(request, Notice, NoticeForm, pk, _("Notice"))
