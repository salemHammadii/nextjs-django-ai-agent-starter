"""One rule, `visible_documents`: owner, book file, file of a task I can see, superuser."""
import pytest

from apps.documents.acl import visible_documents
from apps.library.models import Book
from apps.tasks.models import Project, Task, TaskAttachment

from .helpers import upload

pytestmark = pytest.mark.django_db
URL = "/api/v1/documents"


def add(client, name="a.txt", content=b"hello"):
    return client.post(URL, upload(name, content), format="multipart").json()["id"]


def ids(user):
    return {str(pk) for pk in visible_documents(user).values_list("pk", flat=True)}


def test_nobody_sees_somebody_elses_private_document(admin, bob, client_for):
    doc = add(client_for(bob))
    assert doc not in ids(admin)
    assert client_for(admin).get(f"{URL}/{doc}").status_code == 404
    assert client_for(admin).get(f"{URL}/{doc}/file").status_code == 404


def test_a_book_document_is_public_to_every_signed_in_user(admin, bob, library_admin, client_for):
    doc = add(client_for(library_admin))
    assert doc not in ids(bob)
    Book.objects.create(title="B", author="A", document_id=doc)
    assert doc in ids(bob) and doc in ids(admin)
    assert client_for(bob).get(f"{URL}/{doc}/file").status_code == 200


def test_a_reader_can_see_but_not_delete_a_book_document(bob, library_admin, client_for):
    doc = add(client_for(library_admin))
    Book.objects.create(title="B", author="A", document_id=doc)
    assert client_for(bob).delete(f"{URL}/{doc}").status_code == 403
    assert client_for(library_admin).delete(f"{URL}/{doc}").status_code == 409  # attached: detach it first


def test_a_task_document_is_visible_to_the_task_owner_and_to_admins_only(admin, bob, library_admin, client_for):
    doc = add(client_for(admin))
    task = Task.objects.create(project=Project.objects.create(owner=admin, name="P"), title="T")
    TaskAttachment.objects.create(task=task, document_id=doc)
    assert doc in ids(admin)
    assert doc in ids(library_admin)  # admins read every task, so its files
    assert doc not in ids(bob)


def test_a_superuser_sees_everything(admin, bob, make_user, client_for):
    doc = add(client_for(bob))
    root = make_user("root", is_superuser=True)
    assert doc in ids(root)


def test_anonymous_sees_nothing():
    from django.contrib.auth.models import AnonymousUser

    assert visible_documents(AnonymousUser()).count() == 0


def test_a_document_attached_twice_is_listed_once(admin, library_admin, client_for):
    doc = add(client_for(library_admin))
    Book.objects.create(title="B1", author="A", document_id=doc)
    Book.objects.create(title="B2", author="A", document_id=doc)
    assert visible_documents(admin).filter(pk=doc).count() == 1
