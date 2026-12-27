from django.contrib import admin, messages
from django.utils.html import format_html

from . import services
from .models import Coupon, GatewaySetting, Membership, Payment, Plan, PlanChange, Refund


class PlanChangeInline(admin.TabularInline):
    model = PlanChange
    extra = 0
    can_delete = False
    readonly_fields = ("field", "old_value", "new_value", "changed_by", "changed_at")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "registration_fee", "renewal_fee", "validity_days", "grace_days",
                    "requires_review", "is_default", "is_active")
    list_filter = ("kind", "is_active")
    list_editable = ("registration_fee", "renewal_fee", "validity_days", "is_active")
    inlines = [PlanChangeInline]
    fieldsets = (
        (None, {"fields": ("kind", "name", "description", "is_active", "is_default", "sort_order")}),
        ("Fees and validity", {"fields": ("registration_fee", "renewal_fee", "validity_days", "grace_days",
                                          "reminder_days")}),
        ("Rules", {"fields": ("requires_review", "refund_on_rejection")}),
    )

    def save_model(self, request, obj, form, change):
        obj._changed_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ("code", "discount_type", "value", "kinds", "applies_to", "used_count", "max_uses", "valid_until", "is_active")
    list_filter = ("is_active", "discount_type")
    readonly_fields = ("used_count", "approved_by")

    def save_model(self, request, obj, form, change):
        obj.code = obj.code.upper()
        if not obj.approved_by_id:
            obj.approved_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(GatewaySetting)
class GatewaySettingAdmin(admin.ModelAdmin):
    list_display = ("__str__", "store_id", "min_amount", "max_amount")

    def has_add_permission(self, request):
        return not GatewaySetting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


class RefundInline(admin.TabularInline):
    model = Refund
    extra = 0
    readonly_fields = ("amount", "reason", "status", "reference", "gateway_ref_id", "requested_by", "approved_by",
                       "completed_at", "created_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("tran_id", "created_at", "user", "purpose", "amount", "store_amount", "charge", "method",
                    "status_badge", "receipt_no")
    list_filter = ("status", "purpose", "gateway_mode", "created_at")
    search_fields = ("tran_id", "val_id", "bank_tran_id", "receipt_no", "user__email", "user__mobile")
    date_hierarchy = "created_at"
    inlines = [RefundInline]
    actions = ["recheck", "release_hold", "refund_full", "refund_less_charge"]
    readonly_fields = [f.name for f in Payment._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Gateway charge")
    def charge(self, obj):
        return obj.gateway_charge

    @admin.display(description="Status")
    def status_badge(self, obj):
        color = {"ok": "#1d6b43", "bad": "#9b3328", "warn": "#8a520c", "info": "#1f6476"}.get(obj.status_tone, "#555")
        return format_html('<b style="color:{}">{}</b>', color, obj.get_status_display())

    @admin.action(description="Check again with SSLCommerz")
    def recheck(self, request, qs):
        for p in qs:
            services.confirm(p)
        self.message_user(request, f"Checked {qs.count()} payment(s).")

    @admin.action(description="Accept payments held for review")
    def release_hold(self, request, qs):
        n = 0
        for p in qs.filter(status=Payment.Status.RISK_HOLD):
            services.release_risk_hold(p, request.user)
            n += 1
        self.message_user(request, f"Released {n} payment(s).")

    def _refund(self, request, qs, less_charge):
        for p in qs:
            amount = services.refundable_amount(p)
            if less_charge and p.gateway_charge:
                amount -= p.gateway_charge
            try:
                r = services.issue_refund(p, amount, "Refund by finance", request.user)
                self.message_user(request, f"{p.tran_id}: refund {r.get_status_display()}")
            except ValueError as e:
                self.message_user(request, f"{p.tran_id}: {e}", level=messages.ERROR)

    @admin.action(description="Refund in full")
    def refund_full(self, request, qs):
        self._refund(request, qs, False)

    @admin.action(description="Refund less gateway charge")
    def refund_less_charge(self, request, qs):
        self._refund(request, qs, True)


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("profile", "plan", "starts_at", "ends_at", "is_renewal")
    list_filter = ("is_renewal", "plan__kind")
    search_fields = ("profile__display_name", "profile__user__email")
    raw_id_fields = ("profile", "payment")


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ("reference", "payment", "amount", "status", "created_at", "completed_at")
    list_filter = ("status",)
    readonly_fields = ("payment", "amount", "reason", "status", "reference", "gateway_ref_id", "gateway_data",
                       "requested_by", "approved_by", "completed_at")
