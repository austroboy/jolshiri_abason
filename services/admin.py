from django.contrib import admin

from .models import (Invite, JobEvent, MaintenanceContract, ProviderInfo, Quotation, ServiceCategory, ServiceOffering,
                     ServiceRequest, ServiceReview, StaffNeed, StaffOffer, Technician)


@admin.register(ServiceCategory)
class ServiceCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "name_bn", "group", "staffing", "request_fee", "emergency_fee", "response_hours",
                    "emergency_response_hours", "is_active")
    list_editable = ("request_fee", "emergency_fee", "response_hours", "emergency_response_hours", "is_active")
    list_filter = ("group", "staffing", "is_active")
    search_fields = ("name", "name_bn", "keywords")


class InviteInline(admin.TabularInline):
    model = Invite
    extra = 0


class QuoteInline(admin.TabularInline):
    model = Quotation
    extra = 0


@admin.register(ServiceRequest)
class ServiceRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "category", "owner", "status", "emergency", "fee", "chosen", "created_at")
    list_filter = ("status", "emergency", "category")
    inlines = [InviteInline, QuoteInline]
    raw_id_fields = ("owner", "chosen", "property", "payment", "technician", "accepted_quote", "revisit_of", "contract")


admin.site.register([ProviderInfo, ServiceOffering, Technician, MaintenanceContract, ServiceReview, JobEvent])


@admin.register(StaffOffer)
class StaffOfferAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "provider", "available", "shift", "monthly_rate", "is_active", "created_at")
    list_filter = ("category", "shift", "is_active")
    raw_id_fields = ("provider",)


@admin.register(StaffNeed)
class StaffNeedAdmin(admin.ModelAdmin):
    list_display = ("__str__", "category", "author", "count", "shift", "sector", "status", "expires_on")
    list_filter = ("category", "status", "shift")
    raw_id_fields = ("author",)
