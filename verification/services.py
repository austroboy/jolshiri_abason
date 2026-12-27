from decimal import Decimal

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.http import FileResponse, Http404
from django.utils import timezone

from accounts.models import Profile
from payments.models import Payment

from .models import DocumentAccessLog, DocumentType, VerificationRequest


def current_request(profile, create=True):
    req = profile.verifications.exclude(status__in=[VerificationRequest.Status.APPROVED,
                                                    VerificationRequest.Status.REJECTED]).first()
    if req is None and create:
        req = VerificationRequest.objects.create(profile=profile)
    return req


def missing_required(req):
    have = set(req.documents.values_list("doc_type_id", flat=True))
    return [d for d in DocumentType.for_kind(req.profile.kind) if d.required and d.pk not in have]


def notify(profile, subject, body):
    send_mail(subject, f"Dear {profile.user.full_name},\n\n{body}\n\nJolshiri Abashon",
              settings.DEFAULT_FROM_EMAIL, [profile.user.email], fail_silently=True)


@transaction.atomic
def approve(req, officer, note=""):
    req.status = VerificationRequest.Status.APPROVED
    req.decided_by, req.decided_at, req.officer_note = officer, timezone.now(), note
    req.save()
    p = Profile.objects.select_for_update().get(pk=req.profile_id)
    p.is_verified = True
    if p.status in (Profile.Status.UNDER_REVIEW, Profile.Status.PAYMENT_PENDING) and p.valid_until \
            and p.valid_until > timezone.now():
        p.status = Profile.Status.ACTIVE
    p.status_note = ""
    p.save()
    notify(p, "Your account is approved", f"Your {p.get_kind_display()} account has been verified and is now open.")


@transaction.atomic
def ask_more(req, officer, note):
    req.status = VerificationRequest.Status.NEEDS_MORE
    req.decided_by, req.officer_note = officer, note
    req.save()
    notify(req.profile, "More documents needed", note)


@transaction.atomic
def reject(req, officer, note):
    """Reject and refund by the plan's rule (SRS MEM-10). The applicant may apply again."""
    from payments import services as pay

    req.status = VerificationRequest.Status.REJECTED
    req.decided_by, req.decided_at, req.officer_note = officer, timezone.now(), note
    req.save()
    p = Profile.objects.select_for_update().get(pk=req.profile_id)
    refunded = Decimal("0")
    last = p.memberships.select_related("plan", "payment").filter(payment__status=Payment.Status.PAID).first()
    if last:
        rule = last.plan.refund_on_rejection
        payment = last.payment
        amount = Decimal("0")
        if rule == "full":
            amount = pay.refundable_amount(payment)
        elif rule == "less_charge":
            amount = pay.refundable_amount(payment) - (payment.gateway_charge or Decimal("0"))
        if amount > 0:
            pay.issue_refund(payment, amount, f"Verification rejected: {note[:150]}", officer)
            refunded = amount
        last.ends_at = timezone.now()
        last.save(update_fields=["ends_at"])
    p.is_verified = False
    p.valid_until = None
    p.status = Profile.Status.PAYMENT_PENDING
    p.status_note = note[:255]
    p.save()
    extra = f" A refund of BDT {refunded:.2f} has been sent to your original payment method." if refunded else ""
    notify(p, "Your application was not approved", f"Reason: {note}.{extra} You may apply again.")
    return refunded


def serve_private(request, field_file, label, reason="view"):
    if not field_file:
        raise Http404
    DocumentAccessLog.objects.create(user=request.user, file_name=field_file.name, object_label=label[:255],
                                     reason=reason, ip=request.META.get("REMOTE_ADDR"))
    try:
        f = field_file.open("rb")
    except FileNotFoundError:
        raise Http404
    resp = FileResponse(f)
    resp["Cache-Control"] = "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


def can_review(user):
    return user.is_authenticated and user.has_perm("verification.decide_verification")
