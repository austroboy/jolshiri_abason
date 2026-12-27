from django.contrib import messages as flash
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.decorators import profile_required
from accounts.models import Profile
from core.staff import staff_required
from verification.services import serve_private

from . import services
from .forms import PreferenceForm, ReportForm
from .models import Block, Conversation, HiddenMessage, Member, Message, Report
from .services import ChatError

CONTEXT_TYPES = {c for c, _l in Conversation.CONTEXT_TYPES if c}


def _is_ajax(request):
    return request.headers.get("x-requested-with") == "fetch"


def _conv(request, pk):
    conv = get_object_or_404(Conversation.objects.prefetch_related("members__profile__user"), pk=pk)
    if not conv.member(request.profile):
        raise Http404
    return conv


def _list_ctx(request):
    box = request.GET.get("box", "all")
    q = request.GET.get("q", "")
    return {"convs": services.inbox(request.profile, box, q), "box": box, "q": q}


@profile_required()
def inbox(request):
    services.touch(request.profile)
    return render(request, "messaging/chat.html", {**_list_ctx(request), "conv": None,
                                                   "can_send": request.profile.can_message})


@profile_required()
def inbox_list(request):
    services.touch(request.profile)
    return render(request, "messaging/_list.html", _list_ctx(request))


def _bubbles(request, conv, msgs, other_member):
    me = request.profile
    return [render_to_string("messaging/_bubble.html", {"m": m, "mine": m.sender_id == me.pk,
                                                         "tick": services.tick(m, other_member), "conv": conv},
                             request=request) for m in msgs]


@profile_required()
def thread(request, pk):
    conv = _conv(request, pk)
    me = request.profile
    services.touch(me)
    services.mark_seen(conv, me)
    other = conv.other(me)
    other_member = conv.member(other) if other else None
    msgs = list(services.visible_messages(conv, me))[-200:]
    ctx = {**_list_ctx(request), "conv": conv, "other": other, "msgs": msgs, "other_member": other_member,
           "my_member": conv.member(me), "bubbles": _bubbles(request, conv, msgs, other_member),
           "last_id": msgs[-1].pk if msgs else 0, "status": _status(conv, other),
           "can_send": me.can_message, "blocked": other and services.is_blocked(me, other),
           "i_blocked": other and Block.objects.filter(blocker=me, blocked=other).exists(),
           "quick": services.pref(me).quick_list, "voice": services.CFG["VOICE_NOTES"],
           "report_form": ReportForm(), "poll_ms": services.CFG["POLL_SECONDS"] * 1000}
    return render(request, "messaging/chat.html", ctx)


@profile_required()
def start(request, profile_pk):
    other = get_object_or_404(Profile, pk=profile_pk)
    ctype, cid = "", None
    about = request.GET.get("about", "")
    if ":" in about:
        t, i = about.split(":", 1)
        if t in CONTEXT_TYPES and i.isdigit():
            ctype, cid = t, int(i)
    try:
        conv, _new = services.find_or_start(request.profile, other, ctype, cid)
    except ChatError as e:
        flash.warning(request, str(e))
        if "paid registration" in str(e):
            return redirect("payments:pay_registration")
        return redirect(request.META.get("HTTP_REFERER") or "messaging:inbox")
    return redirect("messaging:thread", pk=conv.pk)


@profile_required()
@require_POST
def send(request, pk):
    conv = _conv(request, pk)
    reply = None
    rid = request.POST.get("reply_to")
    if rid and rid.isdigit():
        reply = conv.messages.filter(pk=rid).first()
    try:
        msg = services.send(conv, request.profile, request.POST.get("text", ""), request.FILES.get("file"), reply)
    except ChatError as e:
        if _is_ajax(request):
            return JsonResponse({"error": str(e)}, status=400)
        flash.error(request, str(e))
        return redirect("messaging:thread", pk=pk)
    if _is_ajax(request):
        return JsonResponse({"id": msg.pk, "html": _bubbles(request, conv, [msg], None)[0]})
    return redirect("messaging:thread", pk=pk)


@profile_required()
def poll(request, pk):
    conv = _conv(request, pk)
    me = request.profile
    services.touch(me)
    after = int(request.GET.get("after") or 0)
    other = conv.other(me)
    other_member = Member.objects.filter(conversation=conv, profile=other).first() if other else None
    visible = services.visible_messages(conv, me)
    new = list(visible.filter(pk__gt=after))
    if new:
        services.mark_seen(conv, me)
    recent_mine = visible.filter(sender=me).order_by("-pk")[:60]
    status = _status(conv, other)
    deleted = list(visible.filter(deleted_for_all=True).order_by("-pk").values_list("pk", flat=True)[:50])
    return JsonResponse({
        "messages": [{"id": m.pk, "html": h} for m, h in zip(new, _bubbles(request, conv, new, other_member))],
        "ticks": {m.pk: services.tick(m, other_member) for m in recent_mine},
        "status": status, "deleted": deleted})


def _status(conv, other):
    from django.utils.timesince import timesince
    if not other:
        return ""
    if services.is_typing(conv, other):
        return _("typing…")
    seen_at, online = services.last_seen(other)
    if online:
        return _("online")
    if seen_at:
        return _("last seen %(t)s ago") % {"t": timesince(seen_at).split(",")[0]}
    return ""


@profile_required()
@require_POST
def typing(request, pk):
    services.set_typing(_conv(request, pk), request.profile)
    return JsonResponse({"ok": True})


@profile_required()
@require_POST
def message_action(request, pk):
    msg = get_object_or_404(Message, pk=pk)
    conv = _conv(request, msg.conversation_id)
    me = request.profile
    act = request.POST.get("action")
    if act == "delete_me":
        HiddenMessage.objects.get_or_create(message=msg, profile=me)
    elif act == "delete_all":
        limit = services.CFG["DELETE_FOR_ALL_MINUTES"]
        if msg.sender_id != me.pk or (timezone.now() - msg.created_at).total_seconds() > limit * 60:
            flash.error(request, _("You can delete for everyone only your own messages, within %(m)s minutes.") % {"m": limit})
        else:
            msg.deleted_for_all = True
            msg.body_enc = ""
            if msg.attachment:
                msg.attachment.delete(save=False)
            msg.save()
    if _is_ajax(request):
        return JsonResponse({"ok": True})
    return redirect("messaging:thread", pk=conv.pk)


@profile_required()
@require_POST
def conv_action(request, pk):
    conv = _conv(request, pk)
    me = request.profile
    m = conv.member(me)
    other = conv.other(me)
    act = request.POST.get("action")
    if act in ("mute", "unmute"):
        m.muted = act == "mute"
    elif act in ("pin", "unpin"):
        m.pinned = act == "pin"
    elif act in ("archive", "unarchive"):
        m.archived = act == "archive"
    elif act == "clear":
        m.cleared_at = timezone.now()
    elif act == "block" and other:
        Block.objects.get_or_create(blocker=me, blocked=other)
        flash.info(request, _("Blocked. They can no longer message you."))
    elif act == "unblock" and other:
        Block.objects.filter(blocker=me, blocked=other).delete()
    elif act == "report" and other:
        form = ReportForm(request.POST)
        if form.is_valid():
            r = form.save(commit=False)
            r.conversation, r.reporter, r.reported = conv, me, other
            r.save()
            flash.success(request, _("Thank you. Our team will look at this conversation."))
    m.save()
    if act == "archive":
        return redirect("messaging:inbox")
    return redirect("messaging:thread", pk=pk)


def attachment(request, pk):
    msg = get_object_or_404(Message.objects.select_related("conversation"), pk=pk)
    if msg.deleted_for_all or not msg.attachment:
        raise Http404
    profile = getattr(request, "profile", None)
    member = profile and msg.conversation.members.filter(profile=profile).exists()
    staff = request.user.has_perm("messaging.review_message_reports") and msg.conversation.reports.exists()
    if not member and not staff:
        raise Http404
    return serve_private(request, msg.attachment, f"Message attachment #{msg.pk}", "message" if member else "report review")


@profile_required()
def preferences(request):
    pref = services.pref(request.profile)
    form = PreferenceForm(request.POST or None, instance=pref)
    if request.method == "POST" and form.is_valid():
        form.save()
        flash.success(request, _("Saved."))
        return redirect("messaging:preferences")
    blocked = Block.objects.filter(blocker=request.profile).select_related("blocked")
    return render(request, "messaging/preferences.html", {"form": form, "blocked": blocked})


@profile_required()
def search(request):
    q = request.GET.get("q", "")
    results = services.search(request.profile, q) if q else []
    return render(request, "messaging/search.html", {"q": q, "results": results})


# ------------------------------------------------------------------ staff


@staff_required("messaging.review_message_reports")
def reports(request):
    status = request.GET.get("status", "open")
    items = Report.objects.filter(status=status).select_related("reporter", "reported", "conversation")
    return render(request, "messaging/reports.html", {"items": items, "status": status})


@staff_required("messaging.review_message_reports")
def report_detail(request, pk):
    r = get_object_or_404(Report.objects.select_related("reporter__user", "reported__user"), pk=pk)
    if request.method == "POST":
        act = request.POST.get("action")
        r.staff_note = request.POST.get("note", "")
        r.handled_by = request.user
        if act == "dismiss":
            r.status = Report.Status.DISMISSED
        elif act in ("warn", "suspend"):
            r.status = Report.Status.ACTIONED
            from core.notify import notify
            if act == "suspend":
                r.reported.status = Profile.Status.SUSPENDED
                r.reported.status_note = (r.staff_note or "Suspended after a report")[:255]
                r.reported.save()
                notify(r.reported, "Your account is suspended", r.reported.status_note)
            else:
                notify(r.reported, "Warning from Jolshiri Abashon", r.staff_note or "Please follow the platform rules.")
        r.save()
        return redirect("messaging:reports")
    reason = request.GET.get("open")
    msgs = []
    if reason:
        # SRS D14: staff read a conversation only for a report, with a logged reason.
        from verification.models import DocumentAccessLog
        DocumentAccessLog.objects.create(user=request.user, file_name=f"conversation:{r.conversation_id}",
                                         object_label=f"Reported conversation #{r.conversation_id}",
                                         reason=f"report {r.pk}: {reason}"[:60], ip=request.META.get("REMOTE_ADDR"))
        msgs = list(r.conversation.messages.select_related("sender").order_by("-created_at")[:100])[::-1]
    return render(request, "messaging/report_detail.html", {"r": r, "msgs": msgs, "opened": bool(reason)})
