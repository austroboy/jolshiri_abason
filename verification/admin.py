from django.contrib import admin

from .models import DocumentAccessLog, DocumentType, VerificationDocument, VerificationRequest


@admin.register(DocumentType)
class DocumentTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "kinds", "required", "has_expiry", "order")
    list_editable = ("required", "has_expiry", "order")


class DocInline(admin.TabularInline):
    model = VerificationDocument
    extra = 0
    fields = ("doc_type", "number", "expires_on", "original_name", "created_at")
    readonly_fields = ("doc_type", "number", "expires_on", "original_name", "created_at")
    can_delete = False


@admin.register(VerificationRequest)
class VerificationRequestAdmin(admin.ModelAdmin):
    list_display = ("profile", "status", "submitted_at", "assigned_to", "decided_by", "decided_at")
    list_filter = ("status", "profile__kind")
    inlines = [DocInline]
    raw_id_fields = ("profile",)


@admin.register(DocumentAccessLog)
class DocumentAccessLogAdmin(admin.ModelAdmin):
    list_display = ("at", "user", "object_label", "reason", "ip")
    readonly_fields = ("at", "user", "file_name", "object_label", "reason", "ip")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
