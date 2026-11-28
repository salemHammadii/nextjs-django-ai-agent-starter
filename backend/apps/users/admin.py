from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import AuthSecurityEvent, AuthSecurityState, LoginAttempt, User
from .services.auth_sessions import invalidate_all_sessions


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "is_active", "is_2fa_enabled")
    list_filter = ("is_active", "is_staff", "is_2fa_enabled", "groups")
    fieldsets = BaseUserAdmin.fieldsets + (("2FA", {"fields": ("is_2fa_enabled",)}),)
    add_fieldsets = BaseUserAdmin.add_fieldsets + (("Profile", {"fields": ("email",)}),)


@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
    list_display = ("identifier", "user", "ip_address", "success", "attempted_at")
    list_filter = ("success", "attempted_at")
    search_fields = ("identifier", "ip_address", "user__username")
    readonly_fields = ("identifier", "user", "ip_address", "user_agent", "success", "attempted_at")
    ordering = ("-attempted_at",)


@admin.register(AuthSecurityState)
class AuthSecurityStateAdmin(admin.ModelAdmin):
    list_display = ("singleton_key", "token_generation", "updated_at", "updated_by")
    readonly_fields = ("singleton_key", "token_generation", "updated_at", "updated_by")
    actions = ("sign_out_everyone",)

    @admin.action(description="Sign out all users")
    def sign_out_everyone(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(request, "Only a superuser can invalidate all sessions.", messages.ERROR)
            return
        result = invalidate_all_sessions(triggered_by=request.user)
        self.message_user(
            request,
            f"Sessions invalidated: generation {result['generation']}, "
            f"{result['tokens_blacklisted']} refresh token(s) blacklisted.",
            messages.SUCCESS,
        )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuthSecurityEvent)
class AuthSecurityEventAdmin(admin.ModelAdmin):
    list_display = ("action", "generation", "tokens_blacklisted", "triggered_by", "created_at")
    readonly_fields = [field.name for field in AuthSecurityEvent._meta.fields]
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
