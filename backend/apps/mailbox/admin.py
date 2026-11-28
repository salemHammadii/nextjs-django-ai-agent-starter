from django.contrib import admin

from .models import ProcessedMail


@admin.register(ProcessedMail)
class ProcessedMailAdmin(admin.ModelAdmin):
    list_display = ("created_at", "sender", "subject", "status", "reason")
    list_filter = ("status",)
    search_fields = ("sender", "subject", "message_id")
    readonly_fields = [f.name for f in ProcessedMail._meta.fields]

    def has_add_permission(self, request):
        return False
