"""Upload, list, ACL, download and delete."""
import pytest
from rest_framework.test import APIClient

from apps.documents import storage
from apps.documents.models import Document

from .helpers import make_docx, upload

pytestmark = pytest.mark.django_db
URL = "/api/v1/documents"


def post(client, name, content, **extra):
    return client.post(URL, {**upload(name, content), **extra}, format="multipart")


class TestUpload:
    def test_requires_authentication(self):
        assert APIClient().post(URL, {}, format="multipart").status_code in (401, 403)

    def test_text_file_is_stored_extracted_and_ready(self, admin, client_for):
        response = post(client_for(admin), "notes.txt", b"Django agents are fun")
        assert response.status_code == 201
        document = Document.objects.get(pk=response.data["id"])
        assert document.owner == admin
        assert document.title == "notes"
        assert document.status == Document.Status.READY  # Celery ran eagerly
        assert document.text == "Django agents are fun"
        assert storage.path_of(document.storage_key).read_bytes() == b"Django agents are fun"

    def test_docx_text_is_extracted(self, admin, client_for):
        response = post(client_for(admin), "plan.docx", make_docx("First paragraph", "Second paragraph"))
        assert Document.objects.get(pk=response.data["id"]).text == "First paragraph\nSecond paragraph"

    def test_custom_title(self, admin, client_for):
        response = post(client_for(admin), "a.txt", b"x", title="My title")
        assert response.data["title"] == "My title"

    def test_unsupported_type_is_rejected(self, admin, client_for):
        response = post(client_for(admin), "malware.exe", b"MZ")
        assert response.status_code == 400
        assert response.json()["code"] == "type_not_allowed"

    def test_too_large_is_rejected(self, admin, client_for, settings):
        settings.DOCUMENT_MAX_UPLOAD_BYTES = 10
        assert post(client_for(admin), "big.txt", b"x" * 11).status_code == 413

    def test_path_traversal_in_the_filename_is_neutralised(self, admin, client_for):
        response = post(client_for(admin), "../../etc/passwd.txt", b"x")
        assert response.data["filename"] == "passwd.txt"

    def test_same_bytes_are_stored_once_but_get_one_row_each(self, admin, bob, client_for):
        first = post(client_for(admin), "a.txt", b"same")
        second = post(client_for(bob), "b.txt", b"same")
        a, b = Document.objects.get(pk=first.data["id"]), Document.objects.get(pk=second.data["id"])
        assert a.storage_key == b.storage_key and a.pk != b.pk
        assert len(list(storage.storage_root().rglob("*.txt"))) == 1

    def test_a_damaged_docx_is_marked_failed_without_crashing(self, admin, client_for):
        response = post(client_for(admin), "broken.docx", b"not a zip")
        assert response.status_code == 201
        assert Document.objects.get(pk=response.data["id"]).status == Document.Status.FAILED

    def test_an_image_has_no_text_but_is_ready(self, admin, client_for):
        response = post(client_for(admin), "pic.png", b"\x89PNG....")
        document = Document.objects.get(pk=response.data["id"])
        assert document.status == Document.Status.READY and document.text == ""


class TestAcl:
    def test_a_user_only_sees_their_own_documents(self, admin, bob, client_for):
        mine = post(client_for(admin), "mine.txt", b"a").data["id"]
        post(client_for(bob), "theirs.txt", b"b")
        ids = [d["id"] for d in client_for(admin).get(URL).json()["results"]]
        assert ids == [mine]

    def test_another_users_document_is_a_404_not_a_403(self, admin, bob, client_for):
        theirs = post(client_for(bob), "theirs.txt", b"b").data["id"]
        for path in (f"{URL}/{theirs}", f"{URL}/{theirs}/file"):
            assert client_for(admin).get(path).status_code == 404
        assert client_for(admin).delete(f"{URL}/{theirs}").status_code == 404
        assert Document.objects.filter(pk=theirs).exists()

    def test_a_superuser_sees_everything(self, admin, make_user, client_for):
        post(client_for(admin), "a.txt", b"a")
        root = make_user("root", is_superuser=True)
        assert client_for(root).get(URL).json()["count"] == 1


class TestDownload:
    def test_attachment_by_default(self, admin, client_for):
        doc_id = post(client_for(admin), "a.txt", b"hello").data["id"]
        response = client_for(admin).get(f"{URL}/{doc_id}/file")
        assert response.status_code == 200
        assert b"".join(response.streaming_content) == b"hello"
        assert response["Content-Disposition"].startswith("attachment")
        assert response["X-Content-Type-Options"] == "nosniff"

    def test_inline_only_for_safe_types(self, admin, client_for):
        client = client_for(admin)
        txt = post(client, "a.txt", b"hello").data["id"]
        docx = post(client, "a.docx", make_docx("x")).data["id"]
        assert client.get(f"{URL}/{txt}/file?disposition=inline")["Content-Disposition"].startswith("inline")
        assert client.get(f"{URL}/{docx}/file?disposition=inline")["Content-Disposition"].startswith("attachment")

    def test_missing_blob_is_410(self, admin, client_for):
        doc_id = post(client_for(admin), "a.txt", b"hello").data["id"]
        storage.delete(Document.objects.get(pk=doc_id).storage_key)
        assert client_for(admin).get(f"{URL}/{doc_id}/file").status_code == 410


class TestDelete:
    def test_delete_removes_row_and_blob(self, admin, client_for):
        doc_id = post(client_for(admin), "a.txt", b"bye").data["id"]
        key = Document.objects.get(pk=doc_id).storage_key
        assert client_for(admin).delete(f"{URL}/{doc_id}").status_code == 204
        assert not Document.objects.filter(pk=doc_id).exists()
        assert not storage.path_of(key).exists()

    def test_shared_blob_survives_while_another_row_uses_it(self, admin, bob, client_for):
        first = post(client_for(admin), "a.txt", b"shared").data["id"]
        second = post(client_for(bob), "b.txt", b"shared").data["id"]
        key = Document.objects.get(pk=first).storage_key
        client_for(admin).delete(f"{URL}/{first}")
        assert storage.path_of(key).exists()
        client_for(bob).delete(f"{URL}/{second}")
        assert not storage.path_of(key).exists()
