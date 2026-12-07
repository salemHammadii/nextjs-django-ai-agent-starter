from rest_framework import serializers

from apps.documents.models import Document


class DocumentSummarySerializer(serializers.ModelSerializer):
    """The few fields another resource embeds (a book, a task) so the front can preview the file."""

    class Meta:
        model = Document
        fields = ("id", "title", "filename", "content_type", "size", "status")
        read_only_fields = fields


class DocumentSerializer(serializers.ModelSerializer):
    owner = serializers.CharField(source="owner.username", read_only=True)
    # Plain-text snippet with ⟦match⟧ markers, set by the list view when searching.
    snippet = serializers.SerializerMethodField()
    # True until an object (book, task) attaches the file: it is purged at `expires_at` otherwise.
    provisional = serializers.BooleanField(source="is_provisional", read_only=True)

    class Meta:
        model = Document
        fields = ("id", "title", "filename", "content_type", "size", "status", "error", "owner", "created_at", "snippet", "page_count", "provisional", "expires_at")
        read_only_fields = fields

    def get_snippet(self, obj) -> str:
        return (self.context.get("snippets") or {}).get(obj.pk, "")


class DocumentUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    title = serializers.CharField(max_length=255, required=False, allow_blank=True)
    # Form uploads: send the file first, attach it with the form (see provisional.py).
    provisional = serializers.BooleanField(required=False, default=False)
