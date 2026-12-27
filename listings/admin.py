from django.contrib import admin

from .models import OwnershipDocument, Property, PropertyChange, PropertyPhoto, SavedSearch


class PhotoInline(admin.TabularInline):
    model = PropertyPhoto
    extra = 0
    fields = ("image", "is_cover", "order", "ahash")
    readonly_fields = ("ahash",)


class DocInline(admin.TabularInline):
    model = OwnershipDocument
    extra = 0
    fields = ("doc_type", "original_name", "created_at")
    readonly_fields = ("doc_type", "original_name", "created_at")


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "sector", "asking_price", "status", "owner", "published_at", "views_count")
    list_filter = ("status", "kind", "sector", "for_developer")
    search_fields = ("title", "plot_no", "road", "owner__display_name", "owner__user__email")
    inlines = [PhotoInline, DocInline]
    raw_id_fields = ("owner", "master_plot", "reviewed_by")


@admin.register(PropertyChange)
class PropertyChangeAdmin(admin.ModelAdmin):
    list_display = ("property", "field", "old_value", "new_value", "by", "at")


admin.site.register(SavedSearch)
