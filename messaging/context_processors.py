def unread(request):
    profile = getattr(request, "profile", None)
    if not profile:
        return {}
    from .services import unread_total
    return {"unread_messages": unread_total(profile)}
