"""Provisional uploads: upload first, attach later, purge what was never attached."""
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.documents import provisional
from apps.documents.models import Document
from apps.documents.tasks import purge_provisional
from apps.library.models import Book

from .helpers import upload

pytestmark = pytest.mark.django_db
URL = "/api/v1/documents"


def add(client, name="a.txt", content=b"hello", **extra):
    return client.post(URL, {**upload(name, content), **extra}, format="multipart").json()


def expire(document_id):
    Document.objects.filter(pk=document_id).update(expires_at=timezone.now() - timedelta(hours=1))


class TestUpload:
    def test_a_provisional_upload_gets_a_deadline(self, admin, client_for, settings):
        settings.DOCUMENT_PROVISIONAL_TTL_HOURS = 6
        body = add(client_for(admin), provisional="1")
        assert body["provisional"] is True and body["expires_at"]
        document = Document.objects.get(pk=body["id"])
        assert timedelta(hours=5) < document.expires_at - timezone.now() <= timedelta(hours=6)

    def test_a_normal_upload_is_permanent(self, admin, client_for):
        body = add(client_for(admin))
        assert body["provisional"] is False and body["expires_at"] is None


class TestAttachableDocument:
    def test_only_my_own_uploads(self, admin, bob, client_for):
        mine = add(client_for(admin), provisional="1")["id"]
        assert provisional.attachable_document(admin, mine).pk.hex == mine.replace("-", "")
        assert provisional.attachable_document(bob, mine) is None  # somebody else's: indistinguishable from missing

    def test_garbage_ids_are_refused_not_raised(self, admin):
        for bad in (None, "", "not-a-uuid", 12, "00000000-0000-0000-0000-000000000000"):
            assert provisional.attachable_document(admin, bad) is None

    def test_anonymous_gets_nothing(self, admin):
        from django.contrib.auth.models import AnonymousUser

        assert provisional.attachable_document(AnonymousUser(), "00000000-0000-0000-0000-000000000000") is None

    def test_confirm_is_idempotent(self, admin, client_for):
        document = Document.objects.get(pk=add(client_for(admin), provisional="1")["id"])
        provisional.confirm(document)
        provisional.confirm(document)
        document.refresh_from_db()
        assert document.expires_at is None


class TestPurge:
    def test_removes_only_expired_unattached_uploads(self, admin, library_admin, client_for):
        client = client_for(library_admin)
        expired = add(client, "old.txt", b"old", provisional="1")["id"]
        fresh = add(client, "new.txt", b"new", provisional="1")["id"]
        permanent = add(client, "keep.txt", b"keep")["id"]
        expire(expired)
        assert provisional.purge_expired() == 1
        remaining = set(Document.objects.values_list("pk", flat=True))
        assert {str(pk) for pk in remaining} == {fresh, permanent}

    def test_an_attached_document_survives_even_if_its_deadline_is_stale(self, library_admin, client_for):
        client = client_for(library_admin)
        doc_id = add(client, "book.txt", b"x", provisional="1")["id"]
        Book.objects.create(title="B", author="A", document_id=doc_id)  # attached WITHOUT confirm: a bug elsewhere
        expire(doc_id)
        assert provisional.purge_expired() == 0
        assert Document.objects.filter(pk=doc_id).exists()

    def test_the_blob_goes_with_the_row(self, admin, client_for):
        from apps.documents import storage

        document = Document.objects.get(pk=add(client_for(admin), provisional="1")["id"])
        key = document.storage_key
        expire(document.pk)
        provisional.purge_expired()
        assert not storage.path_of(key).exists()

    def test_celery_task_and_management_command(self, admin, client_for):
        client = client_for(admin)
        first, second = (add(client, f"{n}.txt", n.encode(), provisional="1")["id"] for n in ("a", "b"))
        expire(first)
        assert purge_provisional.apply().result == 1
        expire(second)
        call_command("purge_provisional_documents")
        assert Document.objects.count() == 0


class TestAbandon:
    def test_deletes_a_provisional_upload(self, admin, client_for):
        client = client_for(admin)
        doc_id = add(client, provisional="1")["id"]
        assert client.delete(f"{URL}/{doc_id}?provisional=1").status_code == 204
        assert not Document.objects.filter(pk=doc_id).exists()

    def test_never_deletes_a_confirmed_document(self, admin, client_for):
        client = client_for(admin)
        permanent = add(client)["id"]
        assert client.delete(f"{URL}/{permanent}?provisional=1").status_code == 204  # same answer: nothing to learn
        assert Document.objects.filter(pk=permanent).exists()

    def test_never_deletes_a_document_that_was_confirmed_by_an_attachment(self, library_admin, client_for):
        client = client_for(library_admin)
        doc_id = add(client, provisional="1")["id"]
        assert client.post("/api/v1/library/books", {"title": "B", "author": "A", "document_id": doc_id}, format="json").status_code == 201
        client.delete(f"{URL}/{doc_id}?provisional=1")
        assert Document.objects.filter(pk=doc_id).exists()

    def test_cannot_abandon_somebody_elses_upload(self, admin, bob, client_for):
        doc_id = add(client_for(bob), provisional="1")["id"]
        client_for(admin).delete(f"{URL}/{doc_id}?provisional=1")
        assert Document.objects.filter(pk=doc_id).exists()
