"""Chunks are saved by the Celery task, `tsv` by a Postgres trigger, and the search uses it."""
import pytest
from django.db import IntegrityError, transaction

from apps.documents import search
from apps.documents.models import Document, DocumentChunk

from .helpers import upload

pytestmark = pytest.mark.django_db
URL = "/api/v1/documents"

MARKDOWN = b"# Handbook\n\nWelcome.\n\n## Borrowing\n\nStudents are borrowing books for two weeks.\n\n## Fines\n\nLate returns cost money.\n"


def add(client, name, content, **extra):
    return client.post(URL, {**upload(name, content), **extra}, format="multipart").json()


def make_document(owner, **extra):
    fields = dict(title="T", filename="t.txt", content_type="text/plain", size=1, sha256="x", storage_key="k")
    return Document.objects.create(owner=owner, **{**fields, **extra})


class TestChunkStorage:
    def test_processing_saves_chunks_with_their_headings(self, admin, client_for):
        body = add(client_for(admin), "handbook.md", MARKDOWN)
        chunks = list(DocumentChunk.objects.filter(document_id=body["id"]))
        assert [c.heading_path for c in chunks] == [["Handbook"], ["Handbook", "Borrowing"], ["Handbook", "Fines"]]
        assert all(c.embedding is None and c.embedding_model == "" for c in chunks)  # RAG is an exercise

    def test_reprocessing_replaces_the_chunks(self, admin, client_for):
        body = add(client_for(admin), "handbook.md", MARKDOWN)
        from apps.documents.tasks import process_document

        process_document.apply(args=[body["id"]])
        assert DocumentChunk.objects.filter(document_id=body["id"]).count() == 3

    def test_the_trigger_fills_tsv_on_insert_and_on_update(self, admin):
        document = make_document(admin)
        chunk = DocumentChunk.objects.create(document=document, index=0, text="Students borrow books")
        chunk.refresh_from_db()
        assert chunk.tsv is not None
        assert DocumentChunk.objects.filter(pk=chunk.pk, tsv="borrow").exists()  # stemming: "borrow" ~ "borrowing"

        DocumentChunk.objects.filter(pk=chunk.pk).update(text="Completely different words")  # raw UPDATE, no save()
        assert not DocumentChunk.objects.filter(pk=chunk.pk, tsv="borrow").exists()
        assert DocumentChunk.objects.filter(pk=chunk.pk, tsv="different").exists()

    def test_heading_path_is_searchable_too(self, admin):
        document = make_document(admin)
        DocumentChunk.objects.create(document=document, index=0, text="body", heading_path=["Penalties"])
        assert DocumentChunk.objects.filter(tsv="penalties").exists()

    def test_constraints(self, admin):
        document = make_document(admin)
        with pytest.raises(IntegrityError), transaction.atomic():
            DocumentChunk.objects.create(document=document, index=0, text="x", page_start=5, page_end=2)
        with pytest.raises(IntegrityError), transaction.atomic():
            DocumentChunk.objects.create(document=document, index=1, text="x", embedding=[0.1] * 1024)  # vector without a model

    def test_reference_is_what_the_agent_cites(self, admin):
        document = make_document(admin, title="Handbook")
        assert DocumentChunk(document=document, index=0, text="x").reference == "Handbook"
        assert DocumentChunk(document=document, index=0, text="x", page_start=4, page_end=4).reference == "Handbook, p. 4"
        assert DocumentChunk(document=document, index=0, text="x", page_start=4, page_end=6).reference == "Handbook, p. 4-6"

    def test_vectors_can_be_stored_with_their_model(self, admin):
        document = make_document(admin)
        chunk = DocumentChunk.objects.create(document=document, index=0, text="x", embedding=[0.5] * 1024, embedding_model="demo")
        chunk.refresh_from_db()
        assert len(chunk.embedding) == 1024 and chunk.embedding_model == "demo"


class TestFullTextFallback:
    def test_stemming_and_a_marked_snippet(self, admin, client_for):
        client = client_for(admin)
        add(client, "handbook.md", MARKDOWN)
        add(client, "other.txt", b"Nothing relevant here")
        body = client.get(URL, {"q": "borrow"}).json()  # the text says "borrowing"
        assert body["mode"] == "database" and body["count"] == 1
        assert search.MARK_START in body["results"][0]["snippet"]

    def test_one_hit_per_document_even_with_many_matching_chunks(self, admin, client_for):
        client = client_for(admin)
        add(client, "handbook.md", MARKDOWN + b"\n## More\n\nBorrowing again.\n")
        assert client.get(URL, {"q": "borrowing"}).json()["count"] == 1

    def test_websearch_syntax_cannot_break_the_query(self, admin, client_for):
        client = client_for(admin)
        add(client, "handbook.md", MARKDOWN)
        for query in ("'", "borrowing & | !", '"unclosed', "a:*b"):
            assert client.get(URL, {"q": query}).status_code == 200

    def test_search_respects_the_acl(self, admin, bob, client_for):
        add(client_for(bob), "secret.md", b"# Secret\n\nThe borrowing plan.")
        assert client_for(admin).get(URL, {"q": "borrowing"}).json()["count"] == 0
        assert client_for(bob).get(URL, {"q": "borrowing"}).json()["count"] == 1

    def test_a_provisional_upload_is_not_in_the_results(self, admin, client_for):
        client = client_for(admin)
        add(client, "draft.md", b"# Draft\n\nThe borrowing plan.", provisional="1")
        assert client.get(URL, {"q": "borrowing"}).json()["count"] == 0
        assert client.get(URL).json()["count"] == 0

    def test_title_and_filename_still_match_documents_without_text(self, admin, client_for):
        client = client_for(admin)
        add(client, "budget.png", b"\x89PNG not really")
        assert client.get(URL, {"q": "budget"}).json()["count"] == 1
