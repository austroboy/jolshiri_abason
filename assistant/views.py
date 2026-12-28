import json

from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from . import engine
from .context import audience
from .models import Conversation, Message

MAX_LEN = 800


def _session(request):
    if not request.session.session_key:
        request.session["jo"] = 1  # an empty session would not be kept
        request.session.save()
    return request.session.session_key


def _own(request, pk):
    qs = Conversation.objects.filter(pk=pk)
    if request.user.is_authenticated:
        return qs.filter(user=request.user).first()
    key = request.session.session_key
    return qs.filter(user=None, session_key=key).first() if key else None


def _lang(request):
    return "bn" if (getattr(request, "LANGUAGE_CODE", "en") or "en").startswith("bn") else "en"


@transaction.non_atomic_requests  # a Gemini call can take seconds; no database transaction is held open
@require_POST
def ask(request):
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"error": "bad request"}, status=400)
    text = (data.get("message") or "").strip()
    if not text:
        return JsonResponse({"error": "empty"}, status=400)
    text = text[:MAX_LEN]
    conv = _own(request, data.get("conversation")) if data.get("conversation") else None
    if not conv:
        p = getattr(request, "active_profile", None)
        conv = Conversation.objects.create(user=request.user if request.user.is_authenticated else None,
                                           session_key="" if request.user.is_authenticated else _session(request),
                                           profile_kind=p.kind if p else "")
    Message.objects.create(conversation=conv, role="user", text=text, lang="")
    if engine.over_limit(request):
        lang = engine.detect_lang(text)
        out = {"text": engine.t("limit", lang), "source": Message.Source.LIMIT, "lang": lang, "model": "", "latency_ms": 0}
    else:
        out = engine.answer(request, conv, text)
    msg = Message.objects.create(conversation=conv, role="assistant", text=out["text"], lang=out["lang"],
                                 source=out["source"], model=out["model"], latency_ms=out["latency_ms"])
    conv.save(update_fields=["updated_at"])
    return JsonResponse({"conversation": conv.pk, "reply": {"id": msg.pk, "text": msg.text, "source": msg.source}})


@require_GET
def history(request):
    conv = _own(request, request.GET.get("conversation")) if request.GET.get("conversation") else None
    if not conv:
        conv = Conversation.objects.filter(user=request.user).first() if request.user.is_authenticated else None
    msgs = list(conv.messages.order_by("-created_at", "-pk")[:40])[::-1] if conv else []
    return JsonResponse({
        "conversation": conv.pk if conv else None,
        "messages": [{"id": m.pk, "role": m.role, "text": m.text, "feedback": m.feedback} for m in msgs],
        "suggestions": engine.suggestions(audience(request), _lang(request)),
    })


@require_POST
def feedback(request):
    try:
        data = json.loads(request.body or b"{}")
        value = max(-1, min(1, int(data.get("value", 0))))
    except (ValueError, TypeError):
        return JsonResponse({"error": "bad request"}, status=400)
    msg = Message.objects.filter(pk=data.get("id"), role="assistant").select_related("conversation").first()
    if not msg or not _own(request, msg.conversation_id):
        raise Http404
    msg.feedback = value
    msg.save(update_fields=["feedback"])
    return JsonResponse({"ok": True})


@require_POST
def reset(request):
    """Start a fresh conversation (the old one stays for the help desk's review)."""
    return JsonResponse({"conversation": None})


def page(request):
    return render(request, "assistant/page.html", {"suggestions": engine.suggestions(audience(request), _lang(request))})
