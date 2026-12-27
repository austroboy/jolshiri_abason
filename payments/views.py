import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from accounts.decorators import profile_required
from accounts.models import Profile

from . import services
from .forms import CheckoutForm
from .models import GatewaySetting, Payment, Plan
from .receipts import receipt_pdf
from .sslcommerz import MOCK_METHODS, GatewayError

log = logging.getLogger("payments")


def fees(request):
    """Public list of plans and prices."""
    groups = []
    for kind, label in Profile.Kind.choices:
        plans = Plan.objects.filter(kind=kind, is_active=True)
        if plans:
            groups.append((kind, label, plans))
    return render(request, "payments/fees.html", {"groups": groups})


@profile_required()
def pay_membership(request):
    profile = request.profile
    if not services.can_pay_membership(profile):
        messages.info(request, _("This account cannot be paid for at the moment."))
        return redirect("accounts:dashboard")
    purpose = services.purpose_for(profile)
    plans = services.plans_for(profile.kind)
    if not plans.exists():
        messages.warning(request, _("No plan is set for this account type yet. Please contact the help desk."))
        return redirect("accounts:dashboard")
    default = services.default_plan(profile.kind)
    form = CheckoutForm(request.POST or None, plans=plans, kind=profile.kind, purpose=purpose,
                        initial={"plan": default})
    chosen = default
    coupon = None
    if request.method == "POST":
        if form.is_valid():
            chosen, coupon = form.cleaned_data["plan"], form.cleaned_data["coupon_code"]
            q = services.quote(chosen, purpose, coupon, profile.kind)
            label = _("Registration") if purpose == Payment.Purpose.REGISTRATION else _("Renewal")
            payment = services.create_payment(
                profile=profile, purpose=purpose, amount=q["amount"], list_amount=q["list_amount"],
                discount=q["discount"], plan=chosen, coupon=q["coupon"],
                description=f"{label}: {profile.get_kind_display()} account, {chosen.name} ({chosen.validity_days} days)")
            try:
                return redirect(services.start_gateway(request, payment))
            except GatewayError as exc:
                payment.status = Payment.Status.FAILED
                payment.failure_reason = str(exc)[:250]
                payment.save()
                messages.error(request, _("The payment gateway could not be reached. Please try again in a few minutes."))
        else:
            pid = request.POST.get("plan")
            chosen = plans.filter(pk=pid).first() if pid and pid.isdigit() else default
    q = services.quote(chosen, purpose, coupon, profile.kind)
    return render(request, "payments/checkout.html", {
        "form": form, "plans": plans, "purpose": purpose, "quote": q, "chosen": chosen,
        "is_renewal": purpose == Payment.Purpose.RENEWAL, "mode": GatewaySetting.load().mode,
    })


@csrf_exempt
def gateway_return(request, outcome):
    """Browser comes back from SSLCommerz. The account opens only after server validation."""
    data = request.POST or request.GET
    tran_id = data.get("tran_id", "")
    payment = Payment.objects.filter(tran_id=tran_id).first()
    if not payment:
        raise Http404
    if outcome == "success":
        services.confirm(payment, data.get("val_id") or None)
    elif not payment.is_final and payment.status != Payment.Status.RISK_HOLD:
        # Ask the gateway before believing the browser.
        payment = services.confirm(payment)
        if not payment.is_final:
            payment.status = Payment.Status.CANCELLED if outcome == "cancel" else Payment.Status.FAILED
            payment.failure_reason = data.get("error", "")[:250] or outcome
            payment.save()
    return redirect("payments:result", tran_id=tran_id)


@csrf_exempt
@require_POST
def ipn(request):
    """Server-to-server notification from SSLCommerz (SRS PAY-03)."""
    post = request.POST
    client = services.gateway()
    if not client.verify_ipn_signature(post):
        log.warning("IPN with bad signature for %s", post.get("tran_id"))
        return HttpResponseBadRequest("bad signature")
    payment = Payment.objects.filter(tran_id=post.get("tran_id", "")).first()
    if not payment:
        return HttpResponseBadRequest("unknown transaction")
    Payment.objects.filter(pk=payment.pk).update(ipn_count=payment.ipn_count + 1)
    if post.get("status") == "VALID" and post.get("val_id"):
        services.confirm(payment, post["val_id"])
    elif post.get("status") in ("FAILED", "CANCELLED", "EXPIRED"):
        services.apply_validation(payment.pk, {"status": post["status"]})
    return HttpResponse("OK")


def _own_payment(request, tran_id):
    p = get_object_or_404(Payment, tran_id=tran_id)
    if p.user_id != request.user.id and not request.user.is_staff:
        raise Http404
    return p


@login_required
def result(request, tran_id):
    payment = _own_payment(request, tran_id)
    if payment.status == Payment.Status.PAID and payment.purpose in ("registration", "renewal"):
        from accounts.middleware import set_active_profile
        if payment.profile.user_id == request.user.id:
            set_active_profile(request, payment.profile)
    return render(request, "payments/result.html", {"p": payment})


@login_required
@require_POST
def recheck(request, tran_id):
    payment = _own_payment(request, tran_id)
    services.confirm(payment)
    return redirect("payments:result", tran_id=tran_id)


@login_required
def history(request):
    qs = Payment.objects.filter(user=request.user).select_related("profile").exclude(status=Payment.Status.INITIATED)
    kind = request.GET.get("account")
    if kind:
        qs = qs.filter(profile__kind=kind)
    memberships = []
    if request.profile:
        memberships = request.profile.memberships.select_related("plan", "payment")[:10]
    return render(request, "payments/history.html", {"payments": qs[:100], "memberships": memberships,
                                                     "kind": kind, "kinds": Profile.Kind.choices})


@login_required
def receipt(request, tran_id):
    payment = _own_payment(request, tran_id)
    if not payment.receipt_no:
        raise Http404
    resp = HttpResponse(receipt_pdf(payment), content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="receipt-{payment.receipt_no}.pdf"'
    return resp


@login_required
def mock_gateway(request, tran_id):
    """Demo payment page, used only when the gateway is set to demo mode."""
    if GatewaySetting.load().mode != GatewaySetting.Mode.MOCK:
        raise Http404
    payment = _own_payment(request, tran_id)
    if request.method == "POST":
        action = request.POST.get("action")
        method = request.POST.get("method") if request.POST.get("method") in MOCK_METHODS else "VISA-Dutch Bangla"
        if action in ("pay", "pay_close", "risk"):
            vid = services.mock_val_id()
            payment.gateway_data = {**payment.gateway_data, "mock_val_id": vid, "mock_method": method,
                                    "mock_risk": "1" if action == "risk" else "0"}
            payment.save(update_fields=["gateway_data"])
            # The gateway's IPN reaches our server even if the browser never returns.
            services.confirm(payment, vid)
            if action == "pay_close":
                messages.info(request, _("Demo: you closed the payment window. The server notification still confirmed the payment."))
                return redirect("payments:history")
            return redirect("payments:result", tran_id=tran_id)
        payment.status = Payment.Status.CANCELLED if action == "cancel" else Payment.Status.FAILED
        payment.failure_reason = "Demo " + (action or "fail")
        payment.save()
        return redirect("payments:result", tran_id=tran_id)
    groups = {}
    for key, (label, _rate) in MOCK_METHODS.items():
        groups.setdefault(label, []).append(key)
    return render(request, "payments/mock_gateway.html", {"p": payment, "groups": groups})
