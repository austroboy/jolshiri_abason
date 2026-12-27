import re
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone

from core.notify import notify

from .models import Block, ChatPreference, Conversation, HiddenMessage, Member, Message

CFG = settings.MESSAGING
OFF_PLATFORM = re.compile(
    r"(bkash|b-kash|nagad|rocket|send\s*money|advance\s*(payment|money)|token\s*money|booking\s*money|"
    r"account\s*(no|number)|a/c|pay\s*(me|first)|transfer\s*to|বিকাশ|নগদ|অগ্রিম)", re.I)
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
FILE_EXT = IMAGE_EXT | {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".txt"}
VOICE_EXT = {".webm", ".ogg", ".m4a", ".mp3", ".wav"}


class ChatError(Exception):
    pass


def pref(profile):
    obj, _c = ChatPreference.objects.get_or_create(profile=profile)
    return obj


def is_blocked(a, b):
    return Block.objects.filter(Q(blocker=a, blocked=b) | Q(blocker=b, blocked=a)).exists()


def find_or_start(me, other, context_type="", context_id=None):
    if not me.can_message:
        raise ChatError("Messaging opens with an active, paid registration.")
    if other.user_id == me.user_id:
        raise ChatError("You cannot message your own account.")
    if other.status in ("closed", "suspended"):
        raise ChatError("This member cannot receive messages.")
    if is_blocked(me, other):
        raise ChatError("You cannot message this member.")
    qs = Conversation.objects.filter(members__profile=me).filter(members__profile=other)\
        .filter(context_type=context_type or "", context_id=context_id)
    conv = qs.first()
    if conv:
        return conv, False
    since = timezone.now() - timedelta(days=1)
    started = Conversation.objects.filter(created_by=me, created_at__gte=since).count()
    if started >= CFG["NEW_CHATS_PER_DAY"]:  # SRS MSG-13
        raise ChatError("You have started the most new chats allowed today. Please try again tomorrow.")
    with transaction.atomic():
        conv = Conversation.objects.create(created_by=me, context_type=context_type or "", context_id=context_id)
        Member.objects.create(conversation=conv, profile=me, last_read_at=timezone.now())
        Member.objects.create(conversation=conv, profile=other)
    return conv, True


def visible_messages(conv, profile):
    m = conv.member(profile)
    qs = conv.messages.select_related("sender", "reply_to").exclude(
        pk__in=HiddenMessage.objects.filter(profile=profile).values("message_id"))
    if m and m.cleared_at:
        qs = qs.filter(created_at__gt=m.cleared_at)
    return qs


def classify(upload):
    import os
    ext = os.path.splitext(upload.name)[1].lower()
    if ext in VOICE_EXT or (upload.content_type or "").startswith("audio/"):
        if not CFG["VOICE_NOTES"]:
            raise ChatError("Voice notes are switched off.")
        return Message.Kind.VOICE
    if ext not in FILE_EXT:
        raise ChatError("This file type cannot be sent. Use a photo, PDF, Word, Excel or text file.")
    if upload.size > CFG["MAX_FILE_MB"] * 1024 * 1024:
        raise ChatError(f"Files can be up to {CFG['MAX_FILE_MB']} MB.")
    return Message.Kind.IMAGE if ext in IMAGE_EXT else Message.Kind.FILE


def send(conv, me, text="", upload=None, reply_to=None):
    if not me.can_message:
        raise ChatError("Renew your registration to send messages.")
    other = conv.other(me)
    if other and is_blocked(me, other):
        raise ChatError("You cannot message this member.")
    text = (text or "").strip()[:4000]
    if not text and not upload:
        raise ChatError("Write a message or attach a file.")
    msg = Message(conversation=conv, sender=me, reply_to=reply_to)
    msg.body = text
    msg.off_platform_warning = bool(OFF_PLATFORM.search(text))  # SRS MSG-11
    if upload:
        msg.kind = classify(upload)
        if msg.kind == Message.Kind.IMAGE:
            from core.images import clean_image
            content, _h = clean_image(upload, max_side=1800)
            msg.attachment.save("i.jpg", content, save=False)
        else:
            msg.attachment = upload
        msg.attachment_name = upload.name[:200]
        msg.attachment_size = upload.size
    msg.save()
    now = msg.created_at
    Conversation.objects.filter(pk=conv.pk).update(last_message_at=now)
    Member.objects.filter(conversation=conv, profile=me).update(last_read_at=now, archived=False)
    Member.objects.filter(conversation=conv).exclude(profile=me).update(archived=False)
    _after_send(conv, me, other, msg)
    return msg


def _after_send(conv, me, other, msg):
    if not other:
        return
    om = conv.member(other)
    p = pref(other)
    # Email only if they have not been online for 10 minutes and the chat is not muted.
    online = p.last_seen_at and p.last_seen_at > timezone.now() - timedelta(minutes=10)
    if om and not om.muted and not online:
        key = f"msg-mail:{conv.pk}:{other.pk}"
        if cache.add(key, 1, 60 * 30):
            from django.urls import reverse
            notify(other, "New message", f"{me.user.full_name} sent you a message.", reverse("messaging:thread", args=[conv.pk]))
    # Automatic away reply, once in 12 hours per chat (SRS: quick replies and away message).
    if p.away_enabled and p.away_message and not msg.is_auto:
        key = f"away:{conv.pk}:{other.pk}"
        if cache.add(key, 1, 60 * 60 * 12):
            auto = Message(conversation=conv, sender=other, is_auto=True)
            auto.body = p.away_message
            auto.save()


def mark_seen(conv, me):
    now = timezone.now()
    Member.objects.filter(conversation=conv, profile=me).update(last_read_at=now, last_delivered_at=now)


def touch(me):
    """Record presence and mark everything addressed to me as delivered."""
    now = timezone.now()
    ChatPreference.objects.update_or_create(profile=me, defaults={"last_seen_at": now})
    Member.objects.filter(profile=me).update(last_delivered_at=now)


def set_typing(conv, me):
    cache.set(f"typing:{conv.pk}:{me.pk}", 1, 6)


def is_typing(conv, profile):
    return bool(profile and cache.get(f"typing:{conv.pk}:{profile.pk}"))


def tick(msg, other_member):
    """'sent', 'delivered' or 'read' for a message I sent."""
    if not other_member:
        return "sent"
    if other_member.last_read_at and other_member.last_read_at >= msg.created_at:
        return "read"
    if other_member.last_delivered_at and other_member.last_delivered_at >= msg.created_at:
        return "delivered"
    return "sent"


def last_seen(profile):
    p = ChatPreference.objects.filter(profile=profile).first()
    if not p or p.hide_last_seen or not p.last_seen_at:
        return None, False
    return p.last_seen_at, p.last_seen_at > timezone.now() - timedelta(seconds=45)


def inbox(me, box="all", q=""):
    members = Member.objects.filter(profile=me).select_related("conversation")
    if box == "archived":
        members = members.filter(archived=True)
    else:
        members = members.filter(archived=False)
    convs = []
    for m in members.order_by("-pinned", "-conversation__last_message_at"):
        c = m.conversation
        c.me = m
        c.peer = c.other(me)
        last = visible_messages(c, me).last()
        c.last = last
        c.unread = visible_messages(c, me).exclude(sender=me).filter(
            created_at__gt=m.last_read_at or timezone.make_aware(timezone.datetime(2000, 1, 1))).count()
        if box == "unread" and not c.unread:
            continue
        if q:
            name = (c.peer.company_name or c.peer.display_name or "") if c.peer else ""
            if q.lower() not in name.lower() and not (last and q.lower() in last.preview.lower()):
                continue
        convs.append(c)
    return convs


def unread_total(me):
    total = 0
    for m in Member.objects.filter(profile=me, muted=False).select_related("conversation"):
        since = m.last_read_at
        qs = m.conversation.messages.exclude(sender=me)
        if since:
            qs = qs.filter(created_at__gt=since)
        if m.cleared_at:
            qs = qs.filter(created_at__gt=m.cleared_at)
        total += 1 if qs.exists() else 0
    return total


def search(me, q, limit=40):
    """Search decrypted text of my recent messages (SRS MSG-08)."""
    q = q.lower().strip()
    if len(q) < 2:
        return []
    out = []
    convs = Conversation.objects.filter(members__profile=me)
    for msg in Message.objects.filter(conversation__in=convs, deleted_for_all=False, kind="text")\
            .select_related("conversation", "sender").order_by("-created_at")[:3000]:
        if q in msg.body.lower():
            out.append(msg)
            if len(out) >= limit:
                break
    return out
