from .models import Profile

SESSION_KEY = "active_profile_id"


class ActiveProfileMiddleware:
    """Attach the profile the user is working in as request.profile."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.profile = None
        if request.user.is_authenticated:
            pid = request.session.get(SESSION_KEY)
            if pid:
                request.profile = (
                    Profile.objects.filter(pk=pid, user=request.user)
                    .exclude(status=Profile.Status.CLOSED)
                    .first()
                )
                if request.profile is None:
                    request.session.pop(SESSION_KEY, None)
                else:
                    from payments.services import refresh_profile_status
                    refresh_profile_status(request.profile)
        return self.get_response(request)


def set_active_profile(request, profile):
    request.session[SESSION_KEY] = profile.pk
    request.profile = profile
