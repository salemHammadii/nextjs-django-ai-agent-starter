from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "filename", "owner", "status", "size", "indexed_at", "created_at")
    list_filter = ("status",)
    search_fields = ("title", "filename", "owner__username")
    readonly_fields = [f.name for f in Document._meta.fields if f.name != "title"]
