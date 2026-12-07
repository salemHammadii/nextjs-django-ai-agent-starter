import mimetypes
import os
import re
import unicodedata
from pathlib import PurePath

from django.conf import settings
from django.db import transaction
from django.http import FileResponse, Http404, JsonResponse
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.documents import lifecycle, provisional, search, storage
from apps.documents.acl import visible_documents
from apps.documents.models import Document
from apps.documents.serializers import DocumentSerializer, DocumentUploadSerializer
from apps.documents.tasks import schedule_processing

# What can be shown INLINE in the browser. Everything else (SVG and HTML can run
# scripts!) is always served as an attachment.
INLINE_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "text/plain",
    "text/csv",
}
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".json", ".log", ".png", ".jpg", ".jpeg", ".gif", ".webp"}
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EXTRA_TYPES = {".docx": DOCX_TYPE, ".md": "text/plain", ".log": "text/plain", ".json": "text/plain"}


def _error(message: str, code: str, http_status: int) -> JsonResponse:
    return JsonResponse({"error": message, "code": code}, status=http_status)


def _safe_filename(name: str) -> str:
    """The base name only (no path), without control characters."""
    base = PurePath(name.replace("\\", "/")).name
    base = "".join(c for c in unicodedata.normalize("NFC", base) if c.isprintable())
    return base[:255] or "document"


def _content_type(filename: str) -> str:
    extension = os.path.splitext(filename)[1].lower()
    return EXTRA_TYPES.get(extension) or mimetypes.guess_type(filename)[0] or "application/octet-stream"


class DocumentListCreateView(APIView):
    """GET /documents?q=... (search) and POST /documents (multipart upload)."""

    parser_classes = [MultiPartParser]

    @property
    def throttle_scope(self):
        # The strict upload quota only applies to POST: reading the list stays free.
        return "upload" if self.request.method == "POST" else None

    def get(self, request):
        query = request.query_params.get("q", "")
        result = search.search(request.user, query)
        snippets = {hit.document.pk: hit.snippet for hit in result.hits}
        data = DocumentSerializer([hit.document for hit in result.hits], many=True, context={"snippets": snippets}).data
        return Response({"count": len(data), "results": data, "mode": result.mode})

    def post(self, request):
        form = DocumentUploadSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        upload = form.validated_data["file"]

        filename = _safe_filename(upload.name)
        extension = os.path.splitext(filename)[1].lower()
        if extension not in ALLOWED_EXTENSIONS:
            return _error(f"File type not allowed ({extension or 'no extension'}).", "type_not_allowed", 400)
        if upload.size > settings.DOCUMENT_MAX_UPLOAD_BYTES:
            return _error("File too large.", "file_too_large", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)

        stored = storage.save(upload, extension)
        title = (form.validated_data.get("title") or "").strip() or re.sub(r"\.[^.]+$", "", filename) or filename
        with transaction.atomic():
            document = Document.objects.create(
                owner=request.user,
                title=title[:255],
                filename=filename,
                content_type=_content_type(filename),
                size=stored.size,
                sha256=stored.sha256,
                storage_key=stored.key,
                expires_at=provisional.new_deadline() if form.validated_data["provisional"] else None,
            )
            schedule_processing(document)
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)


def _get_visible(request, pk) -> Document:
    document = visible_documents(request.user).filter(pk=pk).first()
    if document is None:
        raise Http404  # 404, not 403: do not reveal that the id exists
    return document


class DocumentDetailView(APIView):
    """GET /documents/<id> and DELETE /documents/<id>[?provisional=1]."""

    def get(self, request, pk):
        return Response(DocumentSerializer(_get_visible(request, pk)).data)

    def delete(self, request, pk):
        # "Abandon" (a form was cancelled): only ever removes a PROVISIONAL upload of the
        # caller. Always 204: the answer must not tell a confirmed document from a missing one.
        if request.query_params.get("provisional") in ("1", "true"):
            provisional.abandon(request.user, pk)
            return Response(status=status.HTTP_204_NO_CONTENT)

        document = _get_visible(request, pk)
        # Seeing a document (e.g. a book's file) does not give the right to delete it.
        if document.owner_id != request.user.pk and not request.user.is_superuser:
            return _error("Only the owner can delete this document.", "forbidden", status.HTTP_403_FORBIDDEN)
        if lifecycle.is_attached(document):
            return _error("This document is attached to a book or a task: detach it first.", "document_in_use", 409)
        with transaction.atomic():
            lifecycle.delete_document(document)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DocumentFileView(APIView):
    """GET /documents/<id>/file?disposition=inline|attachment: the bytes."""

    def get(self, request, pk):
        document = _get_visible(request, pk)
        try:
            handle = storage.open_file(document.storage_key)
        except FileNotFoundError:
            return _error("The file is missing from the storage.", "file_missing", 410)

        inline = request.query_params.get("disposition") == "inline" and document.content_type in INLINE_TYPES
        response = FileResponse(handle, content_type=document.content_type, as_attachment=not inline, filename=document.filename)
        # Never interpreted differently from the declared type (no "sniffing" into HTML).
        response["X-Content-Type-Options"] = "nosniff"
        # `sandbox` stops any script in text/HTML-like content, but Chrome's PDF viewer
        # refuses to run inside a sandbox: PDFs are shown by the browser's own viewer.
        if document.content_type != "application/pdf":
            response["Content-Security-Policy"] = "sandbox"
        response["Cache-Control"] = "private, no-store"
        return response
