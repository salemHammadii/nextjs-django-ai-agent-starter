from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from pgvector.django import HnswIndex, VectorField

from apps.core.models import TimeStampedModel

# Read ONCE at import: the dimension is part of the column type and of the HNSW
# index, so changing the setting requires a migration (ALTER the column, rebuild
# the index) and re-embedding every row. See `settings.EMBEDDING_DIMENSIONS`.
EMBEDDING_DIMENSIONS = settings.EMBEDDING_DIMENSIONS


class Document(TimeStampedModel):
    """A file uploaded by a user.

    The database keeps a RELATIVE storage key, never a URL (a signed URL expires,
    a relative key survives a change of storage). The same bytes uploaded twice
    occupy the disk once (content-addressed key) but get one row per uploader.

    Life cycle: a form uploads its file FIRST (provisional: `expires_at` is set),
    then sends the object that attaches it (a book, a task). The attaching code
    confirms the document (`expires_at = None`); what stays provisional past its
    deadline is purged. See `apps/documents/provisional.py`.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"  # text extraction not done yet
        READY = "READY", "Ready"
        FAILED = "FAILED", "Failed"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=255)
    filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=127)
    size = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64, db_index=True)
    storage_key = models.CharField(max_length=255)

    # Filled by the Celery task `documents.process_document`.
    text = models.TextField(blank=True)
    page_count = models.PositiveIntegerField(null=True, blank=True)  # PDFs only
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error = models.CharField(max_length=255, blank=True)
    indexed_at = models.DateTimeField(null=True, blank=True)

    # Provisional upload: NULL = permanent, a date = "delete me after this if nobody attached me".
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)

    # One vector for the whole document (optional: the chunks are what RAG searches).
    # Never filled by the starter: it is part of the RAG exercise.
    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS, null=True, blank=True)
    embedding_model = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(embedding__isnull=True) | ~Q(embedding_model=""), name="document_embedding_has_model"
            ),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def is_provisional(self) -> bool:
        return self.expires_at is not None

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at < timezone.now()


class DocumentChunk(TimeStampedModel):
    """A citable fragment of a document: the unit of search and of RAG.

    Both the full-text search (`tsv`) and, later, the vector search (`embedding`)
    work at the chunk level, so the two can be merged cleanly and the agent can
    cite "title, p. 12" instead of a whole file.
    """

    class Kind(models.TextChoices):
        TEXT = "TEXT", "Text"
        TABLE = "TABLE", "Table"
        FIGURE = "FIGURE", "Figure"

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    index = models.PositiveIntegerField()  # position in the document, from 0
    text = models.TextField()
    page_start = models.PositiveIntegerField(null=True, blank=True)
    page_end = models.PositiveIntegerField(null=True, blank=True)
    heading_path = ArrayField(models.TextField(), default=list, blank=True)  # ["1. Intro", "1.2 Scope"]
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.TEXT)
    token_count = models.PositiveIntegerField(null=True, blank=True)  # approximate (words x 1.3)

    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS, null=True, blank=True)
    # No default on purpose: a vector whose model is unknown cannot be re-embedded
    # or migrated later. The CHECK below refuses a vector without its model name.
    embedding_model = models.CharField(max_length=100, blank=True)

    # Filled by a Postgres TRIGGER (migration 0002), not by Django: Django cannot
    # compute a tsvector on insert, and a GENERATED column cannot include the array
    # `heading_path` (array_to_string is not guaranteed IMMUTABLE).
    tsv = SearchVectorField(null=True, editable=False)

    class Meta:
        ordering = ["document_id", "index"]
        indexes = [
            models.Index(fields=["document", "index"], name="chunk_doc_index_idx"),
            GinIndex(fields=["tsv"], name="chunk_tsv_gin"),
            # Cosine, because the query operator will be CosineDistance: the index
            # opclass MUST match the operator, otherwise the index is never used.
            HnswIndex(
                fields=["embedding"],
                name="chunk_embedding_hnsw",
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(page_end__isnull=True) | Q(page_start__isnull=True) | Q(page_end__gte=F("page_start")),
                name="chunk_pages_consistent",
            ),
            models.CheckConstraint(
                condition=Q(embedding__isnull=True) | ~Q(embedding_model=""), name="chunk_embedding_has_model"
            ),
        ]

    def __str__(self) -> str:
        return f"chunk {self.index} of {self.document_id}"

    @property
    def reference(self) -> str:
        """Displayable citation: title + pages. This is what the agent cites."""
        if not self.page_start:
            return self.document.title
        last = f"-{self.page_end}" if self.page_end and self.page_end != self.page_start else ""
        return f"{self.document.title}, p. {self.page_start}{last}"
