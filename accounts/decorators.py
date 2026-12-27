from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect
from django.utils.translation import gettext as _


def verified_required(view):
    """Logged in, with email and mobile confirmed."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_verified:
            return redirect("accounts:verify")
        return view(request, *args, **kwargs)

    return wrapper


def profile_required(*kinds):
    """A profile must be active in the session, optionally of the given kinds."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not request.user.is_verified:
                return redirect("accounts:verify")
            profile = request.profile
            if profile is None:
                return redirect("accounts:choose_profile")
            if kinds and profile.kind not in kinds:
                messages.warning(request, _("This page belongs to another account type. Switch profile to open it."))
                return redirect("accounts:dashboard")
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def paid_profile_required(*kinds):
    """Active profile that has paid and is inside its validity (SRS MEM-04)."""

    def decorator(view):
        @wraps(profile_required(*kinds)(view))
        def wrapper(request, *args, **kwargs):
            inner = profile_required(*kinds)(_paid_check(view))
            return inner(request, *args, **kwargs)

        return wrapper

    return decorator


def _paid_check(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.profile.is_paid_active:
            messages.info(request, _("This needs an active, paid registration."))
            return redirect("accounts:dashboard")
        return view(request, *args, **kwargs)

    return wrapper
