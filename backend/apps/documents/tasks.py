"""Celery tasks: heavy work happens OUT of the request.

Uploading answers immediately (the file is stored, the row is PENDING); this task
then extracts the text and indexes it. A slow PDF never blocks the upload.
"""
from __future__ import annotations

import logging

from celery import shared_task
from django.db import transaction

from apps.documents import extraction, search, storage
from apps.documents.models import Document

logger = logging.getLogger(__name__)


@shared_task(name="documents.process_document", bind=True, max_retries=2, default_retry_delay=10)
def process_document(self, document_id: str) -> str:
    """Extract the text of a document, then index it. Returns the final status."""
    document = Document.objects.filter(pk=document_id).first()
    if document is None:
        return "missing"  # deleted before the worker got to it

    try:
        document.text = extraction.extract_text(storage.path_of(document.storage_key), document.filename)
        document.status, document.error = Document.Status.READY, ""
    except extraction.UnsupportedFormat as exc:
        # Not an error: this file type simply has no text layer (images, archives...).
        document.text, document.status, document.error = "", Document.Status.READY, f"no text extractor for {exc}"
    except Exception as exc:  # damaged file, missing blob...
        logger.exception("Text extraction failed for document %s", document_id)
        document.status, document.error = Document.Status.FAILED, str(exc)[:255]
    document.save(update_fields=["text", "status", "error", "updated_at"])

    if document.status == Document.Status.READY:
        try:
            search.index_document(document)
        except Exception as exc:
            # Typesense down: retry later; the database search keeps working meanwhile.
            logger.warning("Indexing document %s failed: %s", document_id, exc)
            raise self.retry(exc=exc) from exc
    return document.status


def schedule_processing(document: Document) -> None:
    """Queue the processing once the upload transaction is committed.

    If the broker is unreachable (no Redis in a quick local run) we process
    inline rather than losing the document: the upload still works.
    """

    def _enqueue() -> None:
        try:
            process_document.delay(str(document.pk))
        except Exception:
            logger.warning("Celery broker unreachable: processing document %s inline", document.pk)
            process_document.apply(args=[str(document.pk)])

    transaction.on_commit(_enqueue)
