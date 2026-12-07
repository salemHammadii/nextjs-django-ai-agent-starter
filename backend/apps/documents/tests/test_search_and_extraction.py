"""Search (database fallback and Typesense) and text extraction."""
import os

import pytest

from apps.documents import extraction, search
from apps.documents.models import Document

from .helpers import make_docx, upload

pytestmark = pytest.mark.django_db
URL = "/api/v1/documents"


def add(client, name, content):
    return client.post(URL, upload(name, content), format="multipart").data["id"]


class TestExtraction:
    def test_plain_text_and_docx(self, tmp_path):
        txt = tmp_path / "a.txt"
        txt.write_bytes("café\n\n\n\nbonjour".encode())
        assert extraction.extract_text(txt, "a.txt") == "café\n\nbonjour"
        docx = tmp_path / "a.docx"
        docx.write_bytes(make_docx("One", "Two"))
        assert extraction.extract_text(docx, "a.docx") == "One\nTwo"

    def test_unknown_type_is_unsupported(self, tmp_path):
        with pytest.raises(extraction.UnsupportedFormat):
            extraction.extract_text(tmp_path / "x.png", "x.png")

    def test_pdf_goes_through_pypdf(self, tmp_path):
        pytest.importorskip("pypdf")
        from pypdf import PdfWriter

        path = tmp_path / "blank.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        with open(path, "wb") as handle:
            writer.write(handle)
        assert extraction.extract_text(path, "blank.pdf") == ""  # no text layer: empty, no crash


class TestDatabaseSearch:
    def test_matches_title_filename_and_text_with_a_marked_snippet(self, admin, client_for):
        client = client_for(admin)
        add(client, "meeting.txt", b"We discussed the quarterly budget and hiring plans.")
        add(client, "other.txt", b"Nothing relevant here")

        body = client.get(URL, {"q": "budget"}).json()
        assert body["mode"] == "database" and body["count"] == 1
        assert f"{search.MARK_START}budget{search.MARK_END}" in body["results"][0]["snippet"]

    def test_search_never_crosses_users(self, admin, bob, client_for):
        add(client_for(bob), "secret.txt", b"the secret plan")
        assert client_for(admin).get(URL, {"q": "secret"}).json()["count"] == 0

    def test_empty_query_lists_recent_documents(self, admin, client_for):
        add(client_for(admin), "a.txt", b"a")
        assert client_for(admin).get(URL).json()["count"] == 1


class FakeTypesense:
    """Records calls and returns scripted hits, like the real client."""

    def __init__(self, hits=None, fail=False):
        self.hits, self.fail, self.upserts, self.deleted, self.searches = hits or [], fail, [], [], []
        self.collections = self

    def __getitem__(self, name):
        return self

    @property
    def documents(self):
        return self

    def retrieve(self):
        return {}

    def create(self, schema):
        return schema

    def upsert(self, doc):
        self.upserts.append(doc)

    def search(self, params):
        if self.fail:
            raise ConnectionError("typesense down")
        self.searches.append(params)
        return {"hits": self.hits}


class TestTypesense:
    def test_indexing_pushes_the_document_and_records_the_time(self, admin, settings):
        settings.TYPESENSE_ENABLED = True
        document = Document.objects.create(
            owner=admin, title="T", filename="t.txt", content_type="text/plain", size=1, sha256="x", storage_key="k", text="body"
        )
        fake = FakeTypesense()
        search.index_document(document, client=fake)
        assert fake.upserts[0]["id"] == str(document.pk) and fake.upserts[0]["owner_id"] == str(admin.pk)
        document.refresh_from_db()
        assert document.indexed_at is not None

    def test_hits_are_rechecked_against_the_database(self, admin, bob, settings):
        settings.TYPESENSE_ENABLED = True
        mine = Document.objects.create(owner=admin, title="Mine", filename="m.txt", content_type="text/plain", size=1, sha256="a", storage_key="k1")
        theirs = Document.objects.create(owner=bob, title="Theirs", filename="t.txt", content_type="text/plain", size=1, sha256="b", storage_key="k2")
        # A stale/tampered index returns BOTH ids: Django must only serve what admin may see.
        fake = FakeTypesense(
            hits=[
                {"document": {"id": str(theirs.pk)}, "highlights": [{"snippet": "leak"}]},
                {"document": {"id": str(mine.pk)}, "highlights": [{"snippet": f"a {search.MARK_START}hit{search.MARK_END}"}]},
            ]
        )
        result = search.search(admin, "hit", client=fake)
        assert result.mode == "typesense"
        assert [h.document.pk for h in result.hits] == [mine.pk]
        assert fake.searches[0]["filter_by"] == f"owner_id:={admin.pk} || shared:=true"

    def test_typesense_failure_falls_back_to_the_database(self, admin, settings):
        settings.TYPESENSE_ENABLED = True
        Document.objects.create(owner=admin, title="Budget", filename="b.txt", content_type="text/plain", size=1, sha256="a", storage_key="k")
        result = search.search(admin, "budget", client=FakeTypesense(fail=True))
        assert result.mode == "database" and len(result.hits) == 1


@pytest.mark.skipif(not os.getenv("TYPESENSE_TEST_URL"), reason="set TYPESENSE_TEST_URL=http://localhost:8108 and TYPESENSE_TEST_KEY")
def test_against_a_real_typesense_server(admin, bob, settings):
    from urllib.parse import urlparse

    url = urlparse(os.environ["TYPESENSE_TEST_URL"])
    settings.TYPESENSE_ENABLED = True
    settings.TYPESENSE_HOST, settings.TYPESENSE_PORT, settings.TYPESENSE_PROTOCOL = url.hostname, url.port, url.scheme
    settings.TYPESENSE_API_KEY = os.environ["TYPESENSE_TEST_KEY"]
    client = search.get_client()
    try:
        client.collections[search.COLLECTION].delete()
    except Exception:
        pass

    mine = Document.objects.create(owner=admin, title="Quarterly report", filename="q.txt", content_type="text/plain", size=1, sha256="a", storage_key="k1", text="the budget grew by ten percent")
    other = Document.objects.create(owner=bob, title="Bob budget", filename="b.txt", content_type="text/plain", size=1, sha256="b", storage_key="k2", text="budget budget budget")
    search.index_document(mine)
    search.index_document(other)

    result = search.search(admin, "budget")
    assert result.mode == "typesense"
    assert [h.document.pk for h in result.hits] == [mine.pk]  # bob's document is invisible to admin
    assert search.MARK_START in result.hits[0].snippet
    search.remove_from_index(mine.pk)
    assert search.search(admin, "budget").hits == []
