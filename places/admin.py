from django.contrib import admin

from .models import Place


@admin.register(Place)
class PlaceAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "sector", "lat", "lng", "phone", "open_24h", "is_active")
    list_editable = ("is_active",)
    list_filter = ("kind", "sector", "is_active")
    search_fields = ("name", "name_bn", "address")
