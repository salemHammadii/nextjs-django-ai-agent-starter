"""Full-text search: Typesense first, the database as a fallback.

Principles:
- **Django is the only authority.** The front never talks to Typesense, and every
  hit is re-checked against the database (`acl.visible_documents`) before being
  served. A stale or tampered index can therefore never leak a document.
- **Typesense is optional.** `TYPESENSE_ENABLED=False` (default), or a Typesense
  that is down, falls back to a plain `icontains` on the extracted text.
- Snippets are PLAIN text where matches are wrapped in `MARK_START`/`MARK_END`
  (no HTML), so the front can highlight without `dangerouslySetInnerHTML`.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from apps.documents.acl import visible_documents
from apps.documents.models import Document

logger = logging.getLogger(__name__)

MARK_START = "⟦"  # ⟦
MARK_END = "⟧"  # ⟧
COLLECTION = "documents"
SCHEMA = {
    "name": COLLECTION,
    "fields": [
        {"name": "owner_id", "type": "string", "facet": True},
        {"name": "title", "type": "string"},
        {"name": "filename", "type": "string"},
        {"name": "text", "type": "string", "optional": True},
        {"name": "created_at", "type": "int64"},
    ],
    "default_sorting_field": "created_at",
}


@dataclass(frozen=True)
class Hit:
    document: Document
    snippet: str


@dataclass(frozen=True)
class SearchResult:
    hits: list[Hit]
    mode: str  # "typesense" | "database"


def enabled() -> bool:
    return bool(getattr(settings, "TYPESENSE_ENABLED", False))


def get_client():
    """A Typesense client built from the settings (short timeouts: search must stay snappy)."""
    import typesense

    return typesense.Client(
        {
            "nodes": [
                {
                    "host": settings.TYPESENSE_HOST,
                    "port": str(settings.TYPESENSE_PORT),
                    "protocol": settings.TYPESENSE_PROTOCOL,
                }
            ],
            "api_key": settings.TYPESENSE_API_KEY,
            "connection_timeout_seconds": 2,
        }
    )


def ensure_collection(client) -> None:
    try:
        client.collections[COLLECTION].retrieve()
    except Exception:
        client.collections.create(SCHEMA)


def index_document(document: Document, client=None) -> None:
    """Upsert one document into the index (no-op when Typesense is disabled)."""
    if not enabled():
        return
    client = client or get_client()
    ensure_collection(client)
    client.collections[COLLECTION].documents.upsert(
        {
            "id": str(document.pk),
            "owner_id": str(document.owner_id),
            "title": document.title,
            "filename": document.filename,
            "text": document.text,
            "created_at": int(document.created_at.timestamp()),
        }
    )
    Document.objects.filter(pk=document.pk).update(indexed_at=timezone.now())


def remove_from_index(document_id, client=None) -> None:
    """Best effort: a failure here must never block a deletion."""
    if not enabled():
        return
    try:
        (client or get_client()).collections[COLLECTION].documents[str(document_id)].delete()
    except Exception:
        logger.warning("Could not remove document %s from the Typesense index", document_id)


def _snippet_from_text(text: str, query: str, width: int = 80) -> str:
    """Plain snippet around the first match, marked with MARK_START / MARK_END."""
    position = text.lower().find(query.lower())
    if position < 0:
        return text[: width * 2].replace("\n", " ")
    start, end = max(0, position - width), min(len(text), position + len(query) + width)
    window = text[start:end].replace("\n", " ")
    offset = position - start
    marked = window[:offset] + MARK_START + window[offset : offset + len(query)] + MARK_END + window[offset + len(query) :]
    return ("…" if start else "") + marked + ("…" if end < len(text) else "")


def _search_database(user, query: str) -> SearchResult:
    documents = visible_documents(user).filter(
        Q(title__icontains=query) | Q(filename__icontains=query) | Q(text__icontains=query)
    )[:50]
    return SearchResult([Hit(d, _snippet_from_text(d.text or d.title, query)) for d in documents], "database")


def _search_typesense(user, query: str, client) -> SearchResult:
    params = {
        "q": query,
        "query_by": "title,filename,text",
        "per_page": 50,
        "highlight_start_tag": MARK_START,
        "highlight_end_tag": MARK_END,
        "highlight_affix_num_tokens": 12,
    }
    if not user.is_superuser:
        params["filter_by"] = f"owner_id:={user.pk}"
    found = client.collections[COLLECTION].documents.search(params)

    snippets: dict[str, str] = {}
    order: list[str] = []
    for hit in found.get("hits", []):
        doc_id = hit["document"]["id"]
        order.append(doc_id)
        marked = [h for h in hit.get("highlights", []) if h.get("snippet")]
        # Prefer the match inside the body: a title match alone says little.
        marked.sort(key=lambda h: h.get("field") != "text")
        snippets[doc_id] = marked[0]["snippet"] if marked else ""

    # Re-check every hit against the database: Django is the authority.
    allowed = {str(d.pk): d for d in visible_documents(user).filter(pk__in=order)}
    return SearchResult([Hit(allowed[i], snippets[i]) for i in order if i in allowed], "typesense")


def search(user, query: str, client=None) -> SearchResult:
    query = (query or "").strip()
    if not query:
        return SearchResult([Hit(d, "") for d in visible_documents(user)[:50]], "database")
    if enabled():
        try:
            client = client or get_client()
            ensure_collection(client)
            return _search_typesense(user, query, client)
        except Exception:
            logger.exception("Typesense search failed (q=%r): falling back to the database", query)
    return _search_database(user, query)
