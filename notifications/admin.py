from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("subject", "user", "profile", "created_at", "read_at", "is_broadcast")
    search_fields = ("subject", "user__email")
    list_filter = ("is_broadcast",)
