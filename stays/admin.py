from django.contrib import admin

from .models import (Amenity, BlockedDate, Booking, BookingGuest, HostPenalty, Payout, PayoutAccount, SeasonalPrice,
                     StayIssue, StayListing, StayPhoto, StayReview, StaySetting)


class PhotoInline(admin.TabularInline):
    model = StayPhoto
    extra = 0


class SeasonInline(admin.TabularInline):
    model = SeasonalPrice
    extra = 0


@admin.register(StayListing)
class StayListingAdmin(admin.ModelAdmin):
    list_display = ("title", "host", "status", "base_price", "instant_book", "cancellation_policy", "rating")
    list_filter = ("status", "instant_book", "cancellation_policy")
    inlines = [PhotoInline, SeasonInline]
    raw_id_fields = ("host", "co_host", "property")


class GuestInline(admin.TabularInline):
    model = BookingGuest
    extra = 0


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("code", "listing", "guest", "check_in", "check_out", "status", "stay_total", "deposit",
                    "deposit_status", "released_at", "payout")
    list_filter = ("status", "deposit_status")
    search_fields = ("code", "guest__display_name", "listing__title")
    inlines = [GuestInline]
    raw_id_fields = ("listing", "guest", "payment", "payout")


@admin.register(StaySetting)
class StaySettingAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not StaySetting.objects.exists()


admin.site.register([Amenity, BlockedDate, StayIssue, StayReview, PayoutAccount, Payout, HostPenalty])
