from django.contrib import admin

from .models import Document, DocumentChunk


class ChunkInline(admin.TabularInline):
    model = DocumentChunk
    extra = 0
    can_delete = False
    fields = ("index", "page_start", "page_end", "kind", "token_count", "heading_path")
    readonly_fields = fields
    show_change_link = True


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "filename", "owner", "status", "size", "expires_at", "indexed_at", "created_at")
    list_filter = ("status",)
    search_fields = ("title", "filename", "owner__username")
    readonly_fields = [f.name for f in Document._meta.fields if f.name not in ("title", "embedding")]
    exclude = ("embedding",)  # a 1024-number vector is unreadable in a form
    inlines = [ChunkInline]


@admin.register(DocumentChunk)
class DocumentChunkAdmin(admin.ModelAdmin):
    list_display = ("document", "index", "kind", "page_start", "page_end", "token_count")
    list_filter = ("kind",)
    search_fields = ("text", "document__title")
    readonly_fields = [f.name for f in DocumentChunk._meta.fields]
    exclude = ("embedding", "tsv")
