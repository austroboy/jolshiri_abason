from django.contrib import admin

from .models import Block, ChatPreference, Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("created_at", "reporter", "reported", "reason", "status", "handled_by")
    list_filter = ("status", "reason")
    readonly_fields = ("conversation", "reporter", "reported", "message", "reason", "details", "created_at")


admin.site.register([Block, ChatPreference])
# Conversations and messages are deliberately not in the admin: staff read a chat
# only through a report, and every reading is logged (SRS D14).
