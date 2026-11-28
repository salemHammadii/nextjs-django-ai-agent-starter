from rest_framework import serializers

from apps.documents.models import Document


class DocumentSerializer(serializers.ModelSerializer):
    owner = serializers.CharField(source="owner.username", read_only=True)
    # Plain-text snippet with ⟦match⟧ markers, set by the list view when searching.
    snippet = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = ("id", "title", "filename", "content_type", "size", "status", "error", "owner", "created_at", "snippet")
        read_only_fields = fields

    def get_snippet(self, obj) -> str:
        return (self.context.get("snippets") or {}).get(obj.pk, "")


class DocumentUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    title = serializers.CharField(max_length=255, required=False, allow_blank=True)
