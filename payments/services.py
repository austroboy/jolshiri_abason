"""Payment flow and membership rules. Views stay thin; the rules live here."""
import logging
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile

from .models import GatewaySetting, Membership, Payment, Plan, Refund, ReminderLog
from .sslcommerz import GatewayError, SSLCommerz

log = logging.getLogger("payments")

# Later modules register what happens when their payment is confirmed:
#   EFFECTS["booking"] = confirm_booking   (function taking the Payment)
EFFECTS = {}


def register_effect(purpose):
    def deco(fn):
        EFFECTS[purpose] = fn
        return fn
    return deco


def gateway():
    return SSLCommerz(GatewaySetting.load())


# ------------------------------------------------------------------ prices

def plans_for(kind):
    return Plan.objects.filter(kind=kind, is_active=True)


def default_plan(kind):
    qs = plans_for(kind)
    return qs.filter(is_default=True).first() or qs.first()


def purpose_for(profile):
    # A refunded first registration does not count: the next payment is a new registration.
    if profile.memberships.filter(payment__status=Payment.Status.PAID).exists():
        return Payment.Purpose.RENEWAL
    return Payment.Purpose.REGISTRATION


def can_pay_membership(profile):
    return profile.status in (Profile.Status.PAYMENT_PENDING, Profile.Status.DRAFT, Profile.Status.ACTIVE,
                              Profile.Status.GRACE, Profile.Status.EXPIRED)


def quote(plan, purpose, coupon=None, kind=None):
    list_amount = plan.registration_fee if purpose == Payment.Purpose.REGISTRATION else plan.renewal_fee
    discount = Decimal("0")
    if coupon and coupon.is_usable(kind or plan.kind, purpose):
        discount = coupon.discount_for(list_amount)
    else:
        coupon = None
    return {"list_amount": list_amount, "discount": discount, "amount": list_amount - discount, "coupon": coupon}


# ------------------------------------------------------------------ start

def _urls(request, payment):
    base = GatewaySetting.load().public_base_url.rstrip("/") or request.build_absolute_uri("/").rstrip("/")
    return {
        "success": base + reverse("payments:gateway_return", args=["success"]),
        "fail": base + reverse("payments:gateway_return", args=["fail"]),
        "cancel": base + reverse("payments:gateway_return", args=["cancel"]),
        "ipn": base + reverse("payments:ipn"),
        "mock": reverse("payments:mock_gateway", args=[payment.tran_id]),
    }


def create_payment(*, profile, purpose, amount, description, plan=None, coupon=None, list_amount=None,
                   discount=Decimal("0"), target=None):
    """Create a payment record. Other modules use this for their own fees."""
    p = Payment(user=profile.user, profile=profile, purpose=purpose, amount=amount, description=description,
                plan=plan, coupon=coupon, list_amount=list_amount if list_amount is not None else amount,
                discount=discount, gateway_mode=GatewaySetting.load().mode)
    if target is not None:
        p.target = target
    p.save()
    return p


def start_gateway(request, payment):
    """Open a gateway session and return the address to send the browser to."""
    setting = GatewaySetting.load()
    if payment.amount <= 0:
        complete_without_gateway(payment, method="Waiver")
        return reverse("payments:result", args=[payment.tran_id])
    if payment.amount < setting.min_amount or payment.amount > setting.max_amount:
        raise GatewayError(f"Amount must be between {setting.min_amount} and {setting.max_amount} BDT per payment.")
    user = payment.user
    url, session = gateway().create_session(payment, _urls(request, payment), {
        "name": user.full_name, "email": user.email, "phone": user.mobile})
    payment.session_key = session
    payment.status = Payment.Status.PENDING
    payment.save(update_fields=["session_key", "status", "updated_at"])
    return url


# ------------------------------------------------------------------ confirm

def _dec(value):
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError):
        return None


def confirm(payment_or_tran, val_id=None):
    """Ask the gateway about a payment and apply the answer. Safe to call many times."""
    payment = payment_or_tran if isinstance(payment_or_tran, Payment) else \
        Payment.objects.filter(tran_id=payment_or_tran).first()
    if payment is None or payment.is_final:
        return payment
    client = gateway()
    try:
        data = client.validate(val_id) if val_id else client.query_by_tran_id(payment.tran_id)
    except GatewayError as exc:
        log.warning("Could not confirm %s: %s", payment.tran_id, exc)
        Payment.objects.filter(pk=payment.pk).update(last_checked_at=timezone.now())
        return payment
    return apply_validation(payment.pk, data)


@transaction.atomic
def apply_validation(payment_pk, data):
    payment = Payment.objects.select_for_update().get(pk=payment_pk)
    payment.last_checked_at = timezone.now()
    if payment.is_final:
        payment.save(update_fields=["last_checked_at"])
        return payment
    status = (data or {}).get("status", "")
    if status not in ("VALID", "VALIDATED"):
        if status in ("FAILED", "CANCELLED", "EXPIRED", "INVALID_TRANSACTION"):
            payment.status = Payment.Status.CANCELLED if status == "CANCELLED" else Payment.Status.FAILED
            payment.failure_reason = status
        payment.save()
        return payment

    # SRS PAY-04: transaction, amount and currency must match our order.
    problems = []
    if data.get("tran_id") != payment.tran_id:
        problems.append("transaction ID")
    if _dec(data.get("currency_amount") or data.get("amount")) != payment.amount:
        problems.append("amount")
    if (data.get("currency_type") or data.get("currency") or "BDT") != payment.currency:
        problems.append("currency")
    vid = data.get("val_id")
    if vid and Payment.objects.filter(val_id=vid).exclude(pk=payment.pk).exists():
        problems.append("validation ID already used")
    payment.gateway_data = {**(payment.gateway_data or {}), "validation": data}
    if problems:
        payment.status = Payment.Status.RISK_HOLD
        payment.failure_reason = "Mismatch: " + ", ".join(problems)
        payment.save()
        log.error("Payment %s mismatch: %s", payment.tran_id, problems)
        return payment

    payment.val_id = vid or payment.val_id
    payment.bank_tran_id = data.get("bank_tran_id", "")
    payment.method = data.get("card_type", "")
    payment.card_brand = data.get("card_brand", "")
    payment.store_amount = _dec(data.get("store_amount"))
    payment.risk_level = str(data.get("risk_level", ""))
    payment.risk_title = data.get("risk_title", "")
    if payment.risk_level == "1":  # SRS PAY-06
        payment.status = Payment.Status.RISK_HOLD
        payment.failure_reason = "Gateway marked high risk"
        payment.save()
        return payment
    _mark_paid(payment)
    return payment


def _mark_paid(payment):
    payment.status = Payment.Status.PAID
    payment.paid_at = payment.paid_at or timezone.now()
    payment.assign_receipt_no()
    payment.save()
    if payment.coupon_id:
        from django.db.models import F
        type(payment.coupon).objects.filter(pk=payment.coupon_id).update(used_count=F("used_count") + 1)
    apply_effect(payment)


def complete_without_gateway(payment, method="Waiver", by=None):
    """For full waivers and approved offline deposits (SRS PAY-13)."""
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.is_final:
            return payment
        payment.method = method
        payment.store_amount = payment.amount
        payment.gateway_data = {**payment.gateway_data, "offline_by": getattr(by, "email", None)}
        _mark_paid(payment)
    return payment


def release_risk_hold(payment, by):
    """Finance staff accept a payment that was held for review."""
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.status != Payment.Status.RISK_HOLD:
            return payment
        payment.gateway_data = {**payment.gateway_data, "released_by": by.email}
        _mark_paid(payment)
    return payment


def apply_effect(payment):
    if payment.applied:
        return
    handler = EFFECTS.get(payment.purpose)
    if handler:
        handler(payment)
    payment.applied = True
    payment.save(update_fields=["applied"])


# ------------------------------------------------------------------ membership

@register_effect(Payment.Purpose.REGISTRATION)
@register_effect(Payment.Purpose.RENEWAL)
def apply_membership(payment):
    profile = Profile.objects.select_for_update().get(pk=payment.profile_id)
    plan = payment.plan
    now = timezone.now()
    # Early renewal adds the new period to the end of the current one (SRS MEM-08).
    start = profile.valid_until if profile.valid_until and profile.valid_until > now else now
    end = start + timedelta(days=plan.validity_days)
    Membership.objects.create(profile=profile, plan=plan, payment=payment, starts_at=start, ends_at=end,
                              is_renewal=payment.purpose == Payment.Purpose.RENEWAL)
    profile.valid_from = profile.valid_from or now
    profile.valid_until = end
    if profile.status not in (Profile.Status.SUSPENDED, Profile.Status.CLOSED):
        if plan.requires_review and not profile.is_verified:
            profile.status = Profile.Status.UNDER_REVIEW
        else:
            profile.status = Profile.Status.ACTIVE
    profile.save()


def refresh_profile_status(profile):
    """Move a profile to grace or expired when its validity ends (SRS MEM-09)."""
    if profile.status not in (Profile.Status.ACTIVE, Profile.Status.GRACE) or not profile.valid_until:
        return profile
    now = timezone.now()
    if profile.valid_until >= now:
        if profile.status == Profile.Status.GRACE:
            profile.status = Profile.Status.ACTIVE
            profile.save(update_fields=["status"])
        return profile
    last = profile.memberships.select_related("plan").first()
    grace = last.plan.grace_days if last else 7
    new = Profile.Status.GRACE if now <= profile.valid_until + timedelta(days=grace) else Profile.Status.EXPIRED
    if profile.status != new:
        profile.status = new
        profile.save(update_fields=["status"])
    return profile


def send_renewal_reminders(now=None):
    now = now or timezone.now()
    sent = 0
    qs = Profile.objects.filter(status=Profile.Status.ACTIVE, valid_until__isnull=False)
    for profile in qs.select_related("user"):
        last = profile.memberships.select_related("plan").first()
        days_list = last.plan.reminder_list if last else [30, 15, 7, 1, 0]
        days_left = (profile.valid_until.date() - timezone.localdate(now)).days
        if days_left not in days_list:
            continue
        _obj, created = ReminderLog.objects.get_or_create(profile=profile, valid_until=profile.valid_until,
                                                          days_before=days_left)
        if not created:
            continue
        when = "today" if days_left == 0 else f"in {days_left} days"
        send_mail(f"Your {profile.get_kind_display()} registration ends {when}",
                  f"Dear {profile.user.full_name},\n\nYour {profile.get_kind_display()} registration on Jolshiri Abashon "
                  f"ends on {timezone.localtime(profile.valid_until):%d %B %Y}. Renew from your dashboard to keep your "
                  f"posts visible and messaging open.\n",
                  settings.DEFAULT_FROM_EMAIL, [profile.user.email], fail_silently=True)
        sent += 1
    return sent


# ------------------------------------------------------------------ refunds

def refundable_amount(payment):
    done = sum((r.amount for r in payment.refunds.exclude(status__in=[Refund.Status.FAILED, Refund.Status.REJECTED])),
               Decimal("0"))
    return payment.amount - done


def issue_refund(payment, amount, reason, by=None):
    """Create and send a refund. Returns the Refund."""
    amount = Decimal(amount).quantize(Decimal("0.01"))
    if payment.status not in (Payment.Status.PAID, Payment.Status.PART_REFUNDED):
        raise ValueError("Only paid payments can be refunded.")
    if amount <= 0 or amount > refundable_amount(payment):
        raise ValueError("Refund amount is more than what remains.")
    refund = Refund.objects.create(payment=payment, amount=amount, reason=reason, status=Refund.Status.APPROVED,
                                   requested_by=by, approved_by=by)
    if payment.method in ("Waiver", "Offline deposit"):
        refund.status = Refund.Status.APPROVED
        refund.gateway_data = {"note": "Pay back by bank transfer; not a gateway payment."}
        refund.save()
        _finish_refund(refund)
        return refund
    try:
        res = gateway().refund(payment.bank_tran_id, amount, refund.reference, reason)
    except GatewayError as exc:
        refund.status = Refund.Status.FAILED
        refund.gateway_data = {"error": str(exc)}
        refund.save()
        return refund
    refund.gateway_data = res
    if res.get("APIConnect") == "DONE" and res.get("status") in ("success", "processing"):
        refund.status = Refund.Status.SENT
        refund.gateway_ref_id = res.get("refund_ref_id", "")
        refund.save()
        check_refund(refund)
    else:
        refund.status = Refund.Status.FAILED
        refund.save()
    return refund


def check_refund(refund):
    if refund.status != Refund.Status.SENT:
        return refund
    try:
        res = gateway().refund_status(refund.gateway_ref_id)
    except GatewayError:
        return refund
    if res.get("status") == "refunded":
        _finish_refund(refund)
    return refund


def _finish_refund(refund):
    refund.status = Refund.Status.COMPLETED
    refund.completed_at = timezone.now()
    refund.save()
    p = refund.payment
    p.status = Payment.Status.REFUNDED if refundable_amount(p) <= 0 else Payment.Status.PART_REFUNDED
    p.save(update_fields=["status", "updated_at"])


def mock_val_id():
    return "MOCKVAL" + uuid.uuid4().hex[:14].upper()
