from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .decorators import profile_required, verified_required
from .forms import (IdentityForm, LoginForm, ProfileCreateForm, ProfileEditForm, RegisterForm,
                    ResetConfirmForm, ResetRequestForm, VerifyForm)
from .middleware import SESSION_KEY, set_active_profile
from .models import OTPCode, Profile, User
from .otp import send_code
from .validators import normalize_mobile

NEXT_KEY = "after_login_next"


def _safe_next(request, url):
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}):
        return url
    return None


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:choose_profile")
    nxt = _safe_next(request, request.GET.get("next"))
    if nxt:
        request.session[NEXT_KEY] = nxt
    kind = request.GET.get("type")
    if kind in Profile.Kind.values:
        request.session["wanted_kind"] = kind
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="accounts.backends.EmailOrMobileBackend")
        send_code(request, user, OTPCode.Purpose.EMAIL)
        send_code(request, user, OTPCode.Purpose.MOBILE)
        messages.success(request, _("Identity created. Enter the two codes we sent you."))
        return redirect("accounts:verify")
    return render(request, "accounts/register.html", {"form": form, "step": 1})


@login_required
def verify(request):
    user = request.user
    if user.is_verified:
        return redirect("accounts:choose_profile")
    form = VerifyForm(request.POST or None, user=user)
    if request.method == "POST" and form.is_valid():
        ok = True
        if "email_code" in form.fields:
            if OTPCode.verify_code(user, OTPCode.Purpose.EMAIL, form.cleaned_data["email_code"]):
                user.email_verified = True
            else:
                form.add_error("email_code", _("Wrong or expired code."))
                ok = False
        if "mobile_code" in form.fields:
            if OTPCode.verify_code(user, OTPCode.Purpose.MOBILE, form.cleaned_data["mobile_code"]):
                user.mobile_verified = True
            else:
                form.add_error("mobile_code", _("Wrong or expired code."))
                ok = False
        user.save(update_fields=["email_verified", "mobile_verified"])
        if ok:
            messages.success(request, _("Email and mobile confirmed."))
            kind = request.session.pop("wanted_kind", None)
            if kind:
                return redirect("accounts:add_profile", kind=kind)
            return redirect("accounts:choose_profile")
    return render(request, "accounts/verify.html", {"form": form, "step": 2})


@login_required
@require_POST
def resend_code(request, purpose):
    if purpose not in (OTPCode.Purpose.EMAIL, OTPCode.Purpose.MOBILE):
        raise Http404
    send_code(request, request.user, purpose)
    messages.success(request, _("A new code has been sent."))
    return redirect("accounts:verify")


def login_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:choose_profile")
    nxt = _safe_next(request, request.GET.get("next") or request.POST.get("next"))
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        login(request, user, backend="accounts.backends.EmailOrMobileBackend")
        if nxt:
            request.session[NEXT_KEY] = nxt
        if not user.is_verified:
            return redirect("accounts:verify")
        profiles = list(user.profiles.exclude(status=Profile.Status.CLOSED))
        if len(profiles) == 1:
            set_active_profile(request, profiles[0])
            return redirect(request.session.pop(NEXT_KEY, None) or "accounts:dashboard")
        return redirect("accounts:choose_profile")
    return render(request, "accounts/login.html", {"form": form, "next": nxt or ""})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, _("You have logged out."))
    return redirect("core:home")


@verified_required
def choose_profile(request):
    profiles = list(request.user.profiles.exclude(status=Profile.Status.CLOSED))
    have = {p.kind for p in profiles}
    available = [(k, label, Profile.KIND_HELP[k]) for k, label in Profile.Kind.choices if k not in have]
    return render(request, "accounts/choose_profile.html", {"profiles": profiles, "available": available})


@verified_required
@require_POST
def switch_profile(request, pk):
    profile = get_object_or_404(Profile, pk=pk, user=request.user)
    if profile.status == Profile.Status.CLOSED:
        raise Http404
    set_active_profile(request, profile)
    messages.success(request, _("You are now using your %(kind)s account.") % {"kind": profile.get_kind_display()})
    nxt = request.session.pop(NEXT_KEY, None)
    return redirect(nxt or "accounts:dashboard")


@verified_required
def add_profile(request, kind):
    if kind not in Profile.Kind.values:
        raise Http404
    if request.user.profiles.filter(kind=kind).exists():
        messages.warning(request, _("You already have an account of this type. One email can hold only one of each type."))
        return redirect("accounts:choose_profile")
    initial = {"display_name": request.user.full_name}
    form = ProfileCreateForm(request.POST or None, kind=kind, initial=initial)
    if request.method == "POST" and form.is_valid():
        profile = form.save(commit=False)
        profile.user = request.user
        profile.kind = kind
        profile.status = Profile.Status.PAYMENT_PENDING
        profile.save()
        if kind == Profile.Kind.SERVICE:
            from services.models import ProviderInfo
            ProviderInfo.objects.get_or_create(profile=profile, defaults={
                "provider_type": form.cleaned_data.get("provider_type") or "shop"})
        set_active_profile(request, profile)
        messages.success(request, _("%(kind)s account created. Pay the registration fee to open it.") % {
            "kind": profile.get_kind_display()})
        return redirect("accounts:dashboard")
    return render(request, "accounts/add_profile.html", {
        "form": form, "kind": kind, "kind_label": Profile.Kind(kind).label, "kind_help": Profile.KIND_HELP[kind],
        "step": 3,
    })


@profile_required()
def dashboard(request):
    from .dashboard import build
    profile = request.profile
    return render(request, f"dashboards/{profile.kind}.html", {"profile": profile, **build(request, profile)})


@profile_required()
def profile_settings(request):
    profile = request.profile
    pform = ProfileEditForm(request.POST or None, request.FILES or None, instance=profile, kind=profile.kind,
                            prefix="p")
    iform = IdentityForm(request.POST or None, instance=request.user, prefix="i")
    if request.method == "POST" and pform.is_valid() and iform.is_valid():
        pform.save()
        iform.save()
        messages.success(request, _("Profile saved."))
        return redirect("accounts:settings")
    return render(request, "accounts/settings.html", {"pform": pform, "iform": iform})


@login_required
def security(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    for f in form.fields.values():
        f.widget.attrs["class"] = "input"
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, _("Password changed."))
        return redirect("accounts:security")
    return render(request, "accounts/security.html", {"form": form})


@login_required
@require_POST
def logout_everywhere(request):
    from django.contrib.sessions.models import Session
    from django.utils import timezone
    uid = str(request.user.pk)
    for s in Session.objects.filter(expire_date__gt=timezone.now()):
        if s.get_decoded().get("_auth_user_id") == uid:
            s.delete()
    logout(request)
    messages.info(request, _("You have been logged out on every device."))
    return redirect("accounts:login")


def password_reset(request):
    form = ResetRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        login_value = form.cleaned_data["username"].strip()
        user = None
        if "@" in login_value:
            user = User.objects.filter(email__iexact=login_value).first()
        else:
            try:
                user = User.objects.filter(mobile=normalize_mobile(login_value)).first()
            except ValidationError:
                user = None
        if user:
            send_code(request, user, OTPCode.Purpose.RESET)
            request.session["reset_uid"] = user.pk
        else:
            request.session["reset_uid"] = None
        messages.info(request, _("If the account exists, a code has been sent to its email."))
        return redirect("accounts:password_reset_confirm")
    return render(request, "accounts/password_reset.html", {"form": form})


def password_reset_confirm(request):
    uid = request.session.get("reset_uid")
    user = User.objects.filter(pk=uid).first() if uid else None
    form = ResetConfirmForm(request.POST or None, user=user)
    if request.method == "POST" and form.is_valid():
        if user and OTPCode.verify_code(user, OTPCode.Purpose.RESET, form.cleaned_data["code"]):
            user.set_password(form.cleaned_data["password1"])
            user.save()
            request.session.pop("reset_uid", None)
            messages.success(request, _("Password changed. You can log in now."))
            return redirect("accounts:login")
        form.add_error("code", _("Wrong or expired code."))
    return render(request, "accounts/password_reset_confirm.html", {"form": form})


@verified_required
def profile_public(request, pk):
    profile = get_object_or_404(Profile, pk=pk, status=Profile.Status.ACTIVE)
    return render(request, "accounts/profile_public.html", {"p": profile})


@verified_required
@require_POST
def close_profile(request):
    profile = request.profile
    if not profile:
        return redirect("accounts:choose_profile")
    profile.status = Profile.Status.CLOSED
    profile.save(update_fields=["status"])
    request.session.pop(SESSION_KEY, None)
    messages.info(request, _("The %(kind)s account has been closed.") % {"kind": profile.get_kind_display()})
    return redirect("accounts:choose_profile")
