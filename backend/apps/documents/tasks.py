"""Celery tasks: heavy work happens OUT of the request.

Uploading answers immediately (the file is stored, the row is PENDING); this task
then extracts the text, cuts it into chunks and indexes it. A slow PDF never
blocks the upload.
"""
from __future__ import annotations

import logging

from celery import shared_task
from django.db import transaction

from apps.documents import chunking, extraction, provisional, search, storage
from apps.documents.models import Document, DocumentChunk

logger = logging.getLogger(__name__)


def save_chunks(document: Document, pages: list[extraction.Page]) -> int:
    """Replace the chunks of `document` by a fresh cut of `pages`; returns how many.

    Replace, never append: re-processing a document (retry, new chunker) must not
    leave duplicates. The `tsv` column is filled by the Postgres trigger on insert.
    """
    drafts = chunking.chunk_pages(pages)
    with transaction.atomic():
        document.chunks.all().delete()
        DocumentChunk.objects.bulk_create(
            DocumentChunk(
                document=document,
                index=draft.index,
                text=draft.text,
                page_start=draft.page_start,
                page_end=draft.page_end,
                heading_path=draft.heading_path,
                kind=draft.kind,
                token_count=draft.token_count,
            )
            for draft in drafts
        )
    return len(drafts)


def embed_chunks(document: Document) -> None:
    """TODO (exercise RAG): compute and store the embedding of every chunk.

    Left empty on purpose: the starter indexes text only. The exercise is to
    1. call an embedding model for each `document.chunks` (batch the calls);
    2. save `chunk.embedding` AND `chunk.embedding_model` (a CHECK constraint
       refuses a vector without its model name);
    3. search with `CosineDistance("embedding", query_vector)` (the HNSW index is
       already cosine) and merge the result with the full-text rank.
    The vector size must equal `settings.EMBEDDING_DIMENSIONS`.
    """


@shared_task(name="documents.process_document", bind=True, max_retries=2, default_retry_delay=10)
def process_document(self, document_id: str) -> str:
    """Extract the text of a document, chunk it, then index it. Returns the final status."""
    document = Document.objects.filter(pk=document_id).first()
    if document is None:
        return "missing"  # deleted before the worker got to it

    pages: list[extraction.Page] = []
    try:
        pages = extraction.extract_pages(storage.path_of(document.storage_key), document.filename)
        document.text = pages[0].text if len(pages) == 1 else "\n\n".join(page.text for page in pages)
        document.page_count = len(pages) if pages and pages[0].number else None
        document.status, document.error = Document.Status.READY, ""
    except extraction.UnsupportedFormat as exc:
        # Not an error: this file type simply has no text layer (images, archives...).
        document.text, document.status, document.error = "", Document.Status.READY, f"no text extractor for {exc}"
    except Exception as exc:  # damaged file, missing blob...
        logger.exception("Text extraction failed for document %s", document_id)
        document.status, document.error = Document.Status.FAILED, str(exc)[:255]
    document.save(update_fields=["text", "page_count", "status", "error", "updated_at"])

    if document.status == Document.Status.READY:
        save_chunks(document, pages)
        embed_chunks(document)
        try:
            search.index_document(document)
        except Exception as exc:
            # Typesense down: retry later; the database search keeps working meanwhile.
            logger.warning("Indexing document %s failed: %s", document_id, exc)
            raise self.retry(exc=exc) from exc
    return document.status


@shared_task(name="documents.purge_provisional")
def purge_provisional() -> int:
    """Delete expired provisional uploads. NOT scheduled: the starter runs no Celery beat."""
    return provisional.purge_expired()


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
