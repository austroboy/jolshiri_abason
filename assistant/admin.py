from django.contrib import admin
from django.db.models import Count

from .models import CachedAnswer, Conversation, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    fields = ("created_at", "role", "text", "source", "model", "latency_ms", "feedback")
    readonly_fields = fields
    can_delete = False


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("pk", "user", "profile_kind", "n", "updated_at")
    list_filter = ("profile_kind",)
    search_fields = ("user__email", "messages__text")
    inlines = [MessageInline]
    readonly_fields = ("user", "session_key", "profile_kind")

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(n_msgs=Count("messages"))

    @admin.display(description="messages", ordering="n_msgs")
    def n(self, obj):
        return obj.n_msgs


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "role", "short", "source", "model", "latency_ms", "feedback")
    list_filter = ("role", "source", "feedback", "lang")
    search_fields = ("text",)
    date_hierarchy = "created_at"

    @admin.display(description="text")
    def short(self, obj):
        return obj.text[:90]


@admin.register(CachedAnswer)
class CachedAnswerAdmin(admin.ModelAdmin):
    list_display = ("question", "lang", "audience", "hits", "expires_at")
    list_filter = ("lang", "audience")
    search_fields = ("question", "answer")
