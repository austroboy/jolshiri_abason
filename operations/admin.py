from django.contrib import admin

from .models import FAQ, AuditLog, ContentReport, GateLog, GatePass, Page, Ticket, TicketMessage


class MsgInline(admin.TabularInline):
    model = TicketMessage
    extra = 0
    fields = ("author", "from_staff", "internal", "body", "created_at")
    readonly_fields = ("created_at",)


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("number", "kind", "subject", "raised_by", "status", "priority", "assigned_to", "due_at")
    list_filter = ("kind", "status", "priority", "category")
    search_fields = ("number", "subject")
    inlines = [MsgInline]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("at", "actor_label", "action", "model", "object_repr", "ip")
    list_filter = ("action", "model")
    search_fields = ("actor_label", "object_repr")
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(GatePass)
class GatePassAdmin(admin.ModelAdmin):
    list_display = ("code", "kind", "guest_name", "host", "valid_from", "valid_until", "cancelled")
    list_filter = ("kind", "cancelled")
    search_fields = ("code", "guest_name", "vehicle_no")


admin.site.register(GateLog, list_display=("at", "gate_pass", "code_entered", "direction", "allowed", "reason", "gate"))
admin.site.register(ContentReport, list_display=("target_label", "reason", "reporter", "status", "created_at"))
admin.site.register(Page, list_display=("title", "slug", "is_published", "in_footer", "updated_at"))
admin.site.register(FAQ, list_display=("question", "audience", "order", "is_published"))
