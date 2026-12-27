from django.contrib import admin

from .models import Notice, SiteSetting


@admin.register(SiteSetting)
class SiteSettingAdmin(admin.ModelAdmin):
    list_display = ("site_name", "support_phone", "support_email", "maintenance_mode")

    def has_add_permission(self, request):
        return not SiteSetting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    list_display = ("title", "audience", "pinned", "is_published", "created_at")
    list_filter = ("audience", "is_published", "pinned")
    search_fields = ("title", "body")

from .models import Plot, Sector  # noqa: E402


@admin.register(Sector)
class SectorAdmin(admin.ModelAdmin):
    list_display = ("name", "order", "civilian_purchase_allowed", "stays_enabled", "is_active")
    list_editable = ("order", "civilian_purchase_allowed", "stays_enabled", "is_active")


@admin.register(Plot)
class PlotAdmin(admin.ModelAdmin):
    list_display = ("sector", "road", "plot_no", "size_katha", "allottee_name")
    list_filter = ("sector",)
    search_fields = ("road", "plot_no", "allottee_name")
