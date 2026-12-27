"""Audit trail: records changes to settings, money and decisions, plus sign-ins (SRS SEC-08)."""
import threading
from datetime import date, datetime
from decimal import Decimal

from django.apps import apps
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_delete, post_save, pre_save

_local = threading.local()

# model label -> fields to watch (None = all except IGNORE)
WATCH = {
    "accounts.User": ["email", "mobile", "is_active", "is_staff", "is_superuser"],
    "accounts.Profile": ["status", "is_verified", "valid_until", "display_name"],
    "auth.Group": None,
    "payments.Plan": None, "payments.Coupon": None, "payments.GatewaySetting": None, "payments.Refund": ["status", "amount"],
    "accounting.FinanceSetting": None, "accounting.GatewayChargeRate": None, "accounting.BankAccount": None,
    "accounting.BankDeductionRule": None, "accounting.FiscalPeriod": ["closed", "note"],
    "stays.StaySetting": None, "stays.Payout": ["status", "amount", "reference"], "stays.StayListing": ["status"],
    "stays.PayoutAccount": ["account_name", "account_number", "bank_name", "method", "name_checked"],
    "stays.StayReview": ["hidden"], "services.ServiceReview": ["hidden"],
    "listings.Property": ["status"], "services.ServiceCategory": None, "verification.VerificationRequest": ["status"],
    "core.SiteSetting": None, "core.Sector": None, "core.Notice": ["title", "is_published"],
    "operations.Page": ["title", "is_published"], "operations.Ticket": ["status", "assigned_to", "refund_amount"],
    "operations.ContentReport": ["status", "action"], "operations.GatePass": ["cancelled", "valid_until"],
}
IGNORE = {"updated_at", "created_at", "password", "last_login", "store_password"}
SECRET = {"store_password", "account_number"}


def set_request(request):
    _local.request = request


def current_request():
    return getattr(_local, "request", None)


class AuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        set_request(request)
        try:
            return self.get_response(request)
        finally:
            set_request(None)


def _plain(v):
    if isinstance(v, (Decimal,)):
        return f"{v}"
    if isinstance(v, (datetime, date)):
        return v.isoformat()[:19]
    if v is None or isinstance(v, (int, float, bool, str)):
        return v
    return str(v)


def _snapshot(instance, fields):
    out = {}
    for f in instance._meta.concrete_fields:
        if f.name in IGNORE or (fields is not None and f.name not in fields):
            continue
        out[f.name] = _plain(getattr(instance, f.attname))
    return out


def _ip(request):
    if not request:
        return None
    fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR")) or None


def record(action, *, model="", object_id="", object_repr="", changes=None, user=None, request=None):
    from .models import AuditLog
    request = request or current_request()
    if user is None and request is not None and getattr(request, "user", None) and request.user.is_authenticated:
        user = request.user
    try:
        AuditLog.objects.create(actor=user, actor_label=(user.email if user else "system"), action=action, model=model,
                                object_id=str(object_id)[:40], object_repr=str(object_repr)[:200], changes=changes or {},
                                ip=_ip(request), path=(request.path[:200] if request else ""))
    except Exception:  # noqa: BLE001 - auditing never blocks the action
        import logging
        logging.getLogger("audit").exception("audit write failed")


def _pre(sender, instance, raw=False, **kwargs):
    if raw or not instance.pk:
        instance._audit_before = None
        return
    fields = WATCH[sender._meta.label]
    old = sender._default_manager.filter(pk=instance.pk).first()
    instance._audit_before = _snapshot(old, fields) if old else None


def _post(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    fields = WATCH[sender._meta.label]
    after = _snapshot(instance, fields)
    before = getattr(instance, "_audit_before", None)
    if created or before is None:
        changes = {k: [None, ("•••" if k in SECRET else v)] for k, v in after.items() if v not in (None, "", False)}
        action = "create"
    else:
        changes = {k: [("•••" if k in SECRET else before.get(k)), ("•••" if k in SECRET else v)]
                   for k, v in after.items() if before.get(k) != v}
        action = "update"
        if not changes:
            return
    record(action, model=sender._meta.label, object_id=instance.pk, object_repr=instance, changes=changes)


def _delete(sender, instance, **kwargs):
    record("delete", model=sender._meta.label, object_id=instance.pk, object_repr=instance)


def _login(sender, request, user, **kwargs):
    record("login", model="accounts.User", object_id=user.pk, object_repr=user.email, user=user, request=request)


def _logout(sender, request, user, **kwargs):
    if user:
        record("logout", model="accounts.User", object_id=user.pk, object_repr=user.email, user=user, request=request)


def _failed(sender, credentials, request=None, **kwargs):
    who = credentials.get("username") or credentials.get("email") or ""
    record("login_failed", model="accounts.User", object_repr=who[:100], request=request)


def connect():
    for label in WATCH:
        try:
            model = apps.get_model(label)
        except LookupError:
            continue
        uid = f"audit-{label}"
        pre_save.connect(_pre, sender=model, dispatch_uid=uid + "-pre")
        post_save.connect(_post, sender=model, dispatch_uid=uid + "-post")
        post_delete.connect(_delete, sender=model, dispatch_uid=uid + "-del")
    user_logged_in.connect(_login, dispatch_uid="audit-login")
    user_logged_out.connect(_logout, dispatch_uid="audit-logout")
    user_login_failed.connect(_failed, dispatch_uid="audit-failed")
