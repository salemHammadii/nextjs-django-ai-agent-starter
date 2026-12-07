"""Full-text search: Typesense first, the database as a fallback.

Principles:
- **Django is the only authority.** The front never talks to Typesense, and every
  hit is re-checked against the database (`acl.visible_documents`) before being
  served. A stale or tampered index can therefore never leak a document.
- **Typesense is optional.** `TYPESENSE_ENABLED=False` (default), or a Typesense
  that is down, falls back to a plain `icontains` on the extracted text.
- Snippets are PLAIN text where matches are wrapped in `MARK_START`/`MARK_END`
  (no HTML), so the front can highlight without `dangerouslySetInnerHTML`.
- The database fallback searches the CHUNKS (`DocumentChunk.tsv`, filled by a Postgres
  trigger) with Postgres full-text search, so it ranks and stems ("borrowing" finds
  "borrow"). Hybrid search (vectors + full text) is the RAG exercise.
- A provisional upload (not yet attached to anything) never appears in search results.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from django.contrib.postgres.search import SearchHeadline, SearchQuery, SearchRank
from django.db.models import F, Q
from django.utils import timezone

from apps.documents.acl import visible_documents
from apps.documents.models import Document, DocumentChunk

logger = logging.getLogger(__name__)

MARK_START = "⟦"  # ⟦
MARK_END = "⟧"  # ⟧
COLLECTION = "documents"
# Must match the configuration used by the trigger in migration 0002.
SEARCH_CONFIG = "english"
SCHEMA = {
    "name": COLLECTION,
    "fields": [
        {"name": "owner_id", "type": "string", "facet": True},
        # True for the file of a catalogue book: visible to everybody signed in.
        {"name": "shared", "type": "bool", "facet": True},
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
            "shared": document.books.exists(),
            "title": document.title,
            "filename": document.filename,
            "text": document.text,
            "created_at": int(document.created_at.timestamp()),
        }
    )
    Document.objects.filter(pk=document.pk).update(indexed_at=timezone.now())


def refresh_index(document_id) -> None:
    """Re-index one document by id (best effort): call it when its visibility changed."""
    if not enabled():
        return
    document = Document.objects.filter(pk=document_id).first()
    if document is not None and document.status == Document.Status.READY:
        try:
            index_document(document)
        except Exception:
            logger.warning("Could not refresh document %s in the Typesense index", document_id)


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


def searchable_documents(user):
    """What a search may return: visible AND attached (not a provisional upload)."""
    return visible_documents(user).filter(expires_at__isnull=True)


def _search_database(user, query: str) -> SearchResult:
    documents = searchable_documents(user)
    search_query = SearchQuery(query, config=SEARCH_CONFIG, search_type="websearch")  # safe on any user input

    # 1. Full text on the chunks: best chunk per document, with a marked snippet.
    chunks = (
        DocumentChunk.objects.filter(document__in=documents, tsv=search_query)
        .annotate(
            rank=SearchRank(F("tsv"), search_query),
            snippet=SearchHeadline(
                "text", search_query, config=SEARCH_CONFIG, start_sel=MARK_START, stop_sel=MARK_END, max_words=30, min_words=10
            ),
        )
        .select_related("document")
        .order_by("-rank")[:200]
    )
    hits: dict = {}
    for chunk in chunks:
        hits.setdefault(chunk.document_id, Hit(chunk.document, chunk.snippet.replace(chr(10), " ")))

    # 2. Title / file name matches (also finds documents with no text, e.g. images).
    by_name = documents.filter(Q(title__icontains=query) | Q(filename__icontains=query)).exclude(pk__in=hits)
    for document in by_name[:50]:
        hits[document.pk] = Hit(document, _snippet_from_text(document.text or document.title, query))
    return SearchResult(list(hits.values())[:50], "database")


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
        # A first filter only: the real check is the database one below.
        params["filter_by"] = f"owner_id:={user.pk} || shared:=true"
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
    allowed = {str(d.pk): d for d in searchable_documents(user).filter(pk__in=order)}
    return SearchResult([Hit(allowed[i], snippets[i]) for i in order if i in allowed], "typesense")


def search(user, query: str, client=None) -> SearchResult:
    query = (query or "").strip()
    if not query:
        return SearchResult([Hit(d, "") for d in searchable_documents(user)[:50]], "database")
    if enabled():
        try:
            client = client or get_client()
            ensure_collection(client)
            return _search_typesense(user, query, client)
        except Exception:
            logger.exception("Typesense search failed (q=%r): falling back to the database", query)
    return _search_database(user, query)
