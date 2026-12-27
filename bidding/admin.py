from django.contrib import admin

from .models import (Bid, BidRevision, DeveloperInfo, Milestone, OffPlatformPayment, PortfolioProject, ProgressPost,
                     Project, SiteVisit, Tender, TenderQuestion, Variation)


class BidInline(admin.TabularInline):
    model = Bid
    extra = 0
    fields = ("developer", "arrangement", "total_price", "owner_share_pct", "status", "version", "submitted_at")
    readonly_fields = fields
    can_delete = False


@admin.register(Tender)
class TenderAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "owner", "status", "closes_at", "created_at")
    list_filter = ("kind", "status")
    search_fields = ("title", "owner__display_name")
    inlines = [BidInline]
    raw_id_fields = ("owner", "property", "awarded_bid")


@admin.register(Bid)
class BidAdmin(admin.ModelAdmin):
    list_display = ("tender", "developer", "arrangement", "total_price", "owner_share_pct", "status", "version")
    list_filter = ("status", "arrangement")


class MilestoneInline(admin.TabularInline):
    model = Milestone
    extra = 0


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "developer", "status", "start_date", "planned_finish")
    inlines = [MilestoneInline]


admin.site.register([DeveloperInfo, PortfolioProject, TenderQuestion, BidRevision, ProgressPost, Variation,
                     OffPlatformPayment, SiteVisit])
