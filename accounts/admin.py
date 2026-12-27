from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import OTPCode, Profile, User


class ProfileInline(admin.TabularInline):
    model = Profile
    extra = 0
    fields = ("kind", "display_name", "status", "valid_until", "is_verified")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ("-date_joined",)
    list_display = ("email", "full_name", "mobile", "email_verified", "mobile_verified", "is_staff", "date_joined")
    list_filter = ("is_staff", "is_active", "email_verified", "mobile_verified")
    search_fields = ("email", "full_name", "mobile", "nid_number")
    inlines = [ProfileInline]
    fieldsets = (
        (None, {"fields": ("email", "mobile", "password")}),
        ("Person", {"fields": ("full_name", "nid_number", "preferred_language")}),
        ("Verification", {"fields": ("email_verified", "mobile_verified")}),
        ("Access", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "mobile", "full_name", "password1", "password2")}),)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("display_name", "kind", "user", "status", "valid_until", "is_verified", "created_at")
    list_filter = ("kind", "status", "is_verified")
    search_fields = ("display_name", "company_name", "user__email", "user__mobile")
    raw_id_fields = ("user",)


@admin.register(OTPCode)
class OTPCodeAdmin(admin.ModelAdmin):
    list_display = ("user", "purpose", "created_at", "expires_at", "attempts", "used_at")
    readonly_fields = ("user", "purpose", "code_hash", "created_at", "expires_at", "attempts", "used_at")
