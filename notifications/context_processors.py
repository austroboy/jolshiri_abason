def unread(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    from .models import Notification
    return {"unread_notifications": Notification.objects.filter(user=user, read_at__isnull=True).count()}
