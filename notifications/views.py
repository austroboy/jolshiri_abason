from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _

from .models import Notification, NotificationSetting


@login_required
def notification_list(request):
    qs = Notification.objects.filter(user=request.user).select_related("profile")
    if request.method == "POST":
        if request.POST.get("action") == "read_all":
            qs.filter(read_at__isnull=True).update(read_at=timezone.now())
        elif request.POST.get("action") == "settings":
            s = NotificationSetting.for_user(request.user)
            s.email = bool(request.POST.get("email"))
            s.announcements = bool(request.POST.get("announcements"))
            s.save()
            messages.success(request, _("Saved."))
        return redirect("notifications:list")
    only_unread = request.GET.get("unread") == "1"
    if only_unread:
        qs = qs.filter(read_at__isnull=True)
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "notifications/list.html", {"page": page, "only_unread": only_unread,
                                                       "setting": NotificationSetting.for_user(request.user)})


@login_required
def open_notification(request, pk):
    n = get_object_or_404(Notification, pk=pk, user=request.user)
    if not n.read_at:
        n.read_at = timezone.now()
        n.save(update_fields=["read_at"])
    if n.url and url_has_allowed_host_and_scheme(n.url, allowed_hosts={request.get_host()}):
        if n.profile_id and getattr(request, "profile", None) and request.profile.pk != n.profile_id \
                and n.profile.user_id == request.user.pk:
            request.session["active_profile_id"] = n.profile_id
        return redirect(n.url)
    return redirect("notifications:list")
