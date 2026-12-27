"""One place to tell a member something: in the app, by e-mail, and through an optional hook (for SMS)."""
import logging

from django.conf import settings
from django.core.mail import send_mail

log = logging.getLogger("notify")

ALWAYS_EMAIL = ("code", "password", "receipt", "payment", "refund", "security")


def notify(profile, subject, body, url="", broadcast=False):
    user = getattr(profile, "user", profile)
    prof = profile if profile is not user else None
    from notifications.models import Notification, NotificationSetting
    try:
        Notification.objects.create(user=user, profile=prof, subject=subject[:200], body=body, url=url or "",
                                    is_broadcast=broadcast)
    except Exception:  # never break the caller
        log.exception("in-app notification failed")
    pref = NotificationSetting.objects.filter(user=user).first()
    wants_email = pref.email if pref else True
    if broadcast and pref and not pref.announcements:
        return
    if wants_email or any(w in subject.lower() for w in ALWAYS_EMAIL):
        text = f"Dear {user.full_name},\n\n{body}\n"
        if url:
            text += f"\nOpen: {url}\n"
        text += "\nJolshiri Abashon"
        send_mail(subject, text, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
    hook = getattr(settings, "NOTIFY_HOOK", None)
    if hook:
        from django.utils.module_loading import import_string
        try:
            import_string(hook)(profile, subject, body, url)
        except Exception:  # never break the caller
            log.exception("notify hook failed")
