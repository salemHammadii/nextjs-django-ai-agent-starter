"""Task rules and API: ownership is the whole security model here."""
import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.tasks import services
from apps.tasks.models import Project, Task

pytestmark = pytest.mark.django_db
PROJECTS, TASKS = "/api/v1/tasks/projects", "/api/v1/tasks/items"


@pytest.fixture
def project(admin):
    return Project.objects.create(owner=admin, name="Learn")


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


class TestRules:
    def test_create_task_in_my_project(self, admin, project):
        task = services.create_task(admin, project_id=project.pk, title="  Write tests  ")
        assert task.title == "Write tests" and task.status == Task.Status.TODO

    def test_someone_elses_project_does_not_exist_for_me(self, bob, project):
        with pytest.raises(services.TaskError) as error:
            services.create_task(bob, project_id=project.pk, title="x")
        assert error.value.code == "project_not_found"

    def test_a_title_is_required(self, admin, project):
        with pytest.raises(services.TaskError) as error:
            services.create_task(admin, project_id=project.pk, title="   ")
        assert error.value.code == "title_required"

    def test_done_sets_completed_at_and_reopening_clears_it(self, admin, project):
        task = services.create_task(admin, project_id=project.pk, title="x")
        assert services.set_status(admin, task.pk, "DONE").completed_at is not None
        assert services.set_status(admin, task.pk, "DOING").completed_at is None

    def test_invalid_status_and_foreign_task(self, admin, bob, project):
        task = services.create_task(admin, project_id=project.pk, title="x")
        with pytest.raises(services.TaskError) as invalid:
            services.set_status(admin, task.pk, "WHATEVER")
        assert invalid.value.code == "invalid_status"
        with pytest.raises(services.TaskError) as foreign:
            services.set_status(bob, task.pk, "DONE")
        assert foreign.value.code == "task_not_found"


class TestApi:
    def test_requires_authentication(self):
        assert APIClient().get(TASKS).status_code in (401, 403)

    def test_create_project_and_count_its_tasks(self, admin):
        created = client_for(admin).post(PROJECTS, {"name": "P"}, format="json")
        assert created.status_code == 201
        pid = created.json()["id"]
        client_for(admin).post(TASKS, {"project": pid, "title": "one"}, format="json")
        second = client_for(admin).post(TASKS, {"project": pid, "title": "two"}, format="json").json()["id"]
        client_for(admin).patch(f"{TASKS}/{second}", {"status": "DONE"}, format="json")
        listed = client_for(admin).get(PROJECTS).json()["results"][0]
        assert (listed["task_count"], listed["open_count"]) == (2, 1)

    def test_status_patch_goes_through_the_service(self, admin, project):
        task = services.create_task(admin, project_id=project.pk, title="x")
        body = client_for(admin).patch(f"{TASKS}/{task.pk}", {"status": "DONE", "title": "renamed"}, format="json").json()
        assert body["status"] == "DONE" and body["completed_at"] and body["title"] == "renamed"
        bad = client_for(admin).patch(f"{TASKS}/{task.pk}", {"status": "NOPE"}, format="json")
        assert bad.status_code == 400 and bad.json()["code"] == "invalid_status"

    def test_users_never_see_each_others_data(self, admin, bob, project):
        task = services.create_task(admin, project_id=project.pk, title="secret")
        assert client_for(bob).get(PROJECTS).json()["count"] == 0
        assert client_for(bob).get(TASKS).json()["count"] == 0
        for method, url in (("get", f"{TASKS}/{task.pk}"), ("delete", f"{TASKS}/{task.pk}"), ("get", f"{PROJECTS}/{project.pk}")):
            assert getattr(client_for(bob), method)(url).status_code == 404
        assert Task.objects.filter(pk=task.pk).exists()

    def test_cannot_put_a_task_in_someone_elses_project(self, admin, bob, project):
        response = client_for(bob).post(TASKS, {"project": str(project.pk), "title": "intruder"}, format="json")
        assert response.status_code == 400
        assert not Task.objects.filter(title="intruder").exists()

    def test_cannot_move_a_task_to_someone_elses_project(self, admin, bob, project):
        mine = Project.objects.create(owner=bob, name="Mine")
        task = services.create_task(bob, project_id=mine.pk, title="t")
        response = client_for(bob).patch(f"{TASKS}/{task.pk}", {"project": str(project.pk)}, format="json")
        assert response.status_code == 400

    def test_filters(self, admin, project):
        services.create_task(admin, project_id=project.pk, title="Write docs")
        done = services.create_task(admin, project_id=project.pk, title="Ship it")
        services.set_status(admin, done.pk, "DONE")
        assert client_for(admin).get(TASKS, {"status": "DONE"}).json()["count"] == 1
        assert client_for(admin).get(TASKS, {"q": "docs"}).json()["count"] == 1
        assert client_for(admin).get(TASKS, {"project": str(project.pk)}).json()["count"] == 2

    def test_deleting_a_project_deletes_its_tasks(self, admin, project):
        services.create_task(admin, project_id=project.pk, title="x")
        assert client_for(admin).delete(f"{PROJECTS}/{project.pk}").status_code == 204
        assert Task.objects.count() == 0


def test_seed_is_idempotent(admin, bob):
    call_command("seed_demo_tasks")
    call_command("seed_demo_tasks")
    assert Project.objects.filter(owner=admin).count() == 2
    assert Task.objects.filter(project__owner=admin, status="DONE").count() == 2
    assert Task.objects.filter(project__owner=admin).count() == 6


class TestAdminsRead:
    """Everyone manages their own tasks; library admins can READ all of them, never change them."""

    def test_an_admin_sees_other_users_tasks(self, library_admin, project, admin):
        task = services.create_task(admin, project_id=project.pk, title="mine")
        client = client_for(library_admin)
        assert client.get(TASKS).json()["count"] == 1
        assert client.get(f"{TASKS}/{task.pk}").status_code == 200
        assert client.get(PROJECTS).json()["count"] == 1

    def test_but_cannot_change_them(self, library_admin, project, admin):
        task = services.create_task(admin, project_id=project.pk, title="mine")
        client = client_for(library_admin)
        assert client.patch(f"{TASKS}/{task.pk}", {"title": "x"}, format="json").status_code == 403
        assert client.patch(f"{TASKS}/{task.pk}", {"status": "DONE"}, format="json").status_code == 403
        assert client.delete(f"{TASKS}/{task.pk}").status_code == 403
        assert client.delete(f"{PROJECTS}/{project.pk}").status_code == 403
        assert client.post(TASKS, {"project": str(project.pk), "title": "intruder"}, format="json").status_code == 400
        with pytest.raises(services.TaskError):
            services.set_status(library_admin, task.pk, "DONE")

    def test_a_reader_still_sees_only_their_own(self, bob, project, admin):
        services.create_task(admin, project_id=project.pk, title="mine")
        assert client_for(bob).get(TASKS).json()["count"] == 0


class TestAttachments:
    def provisional(self, user, name="spec.txt", content=b"hello"):
        from apps.documents.tests.helpers import upload

        response = client_for(user).post("/api/v1/documents", {**upload(name, content), "provisional": "1"}, format="multipart")
        return response.json()["id"]

    def test_attach_on_create_confirms_the_uploads(self, admin, project):
        from apps.documents.models import Document

        first, second = self.provisional(admin, "a.txt", b"a"), self.provisional(admin, "b.txt", b"b")
        response = client_for(admin).post(
            TASKS, {"project": str(project.pk), "title": "with files", "document_ids": [first, second]}, format="json"
        )
        assert response.status_code == 201
        assert sorted(a["filename"] for a in response.json()["attachments"]) == ["a.txt", "b.txt"]
        assert Document.objects.filter(expires_at__isnull=False).count() == 0

    def test_attach_on_update_is_additive_and_idempotent(self, admin, project):
        task = services.create_task(admin, project_id=project.pk, title="t")
        first, second = self.provisional(admin, "a.txt", b"a"), self.provisional(admin, "b.txt", b"b")
        client_for(admin).patch(f"{TASKS}/{task.pk}", {"document_ids": [first]}, format="json")
        body = client_for(admin).patch(f"{TASKS}/{task.pk}", {"document_ids": [first, second]}, format="json").json()
        assert len(body["attachments"]) == 2

    def test_somebody_elses_upload_is_refused_and_nothing_is_attached(self, admin, bob, project):
        mine, theirs = self.provisional(admin, "a.txt", b"a"), self.provisional(bob, "b.txt", b"b")
        response = client_for(admin).post(
            TASKS, {"project": str(project.pk), "title": "x", "document_ids": [mine, theirs]}, format="json"
        )
        assert response.status_code == 400 and response.json()["code"] == "document_not_found"
        assert not Task.objects.filter(title="x").exists()  # the whole request rolled back
        from apps.documents.models import Document

        assert Document.objects.get(pk=mine).expires_at is not None  # still provisional

    def test_detach_removes_the_link_and_the_orphan_document(self, admin, project):
        from apps.documents.models import Document

        task = services.create_task(admin, project_id=project.pk, title="t")
        doc = self.provisional(admin)
        client_for(admin).patch(f"{TASKS}/{task.pk}", {"document_ids": [doc]}, format="json")
        assert client_for(admin).delete(f"{TASKS}/{task.pk}/attachments/{doc}").status_code == 204
        assert task.documents.count() == 0 and not Document.objects.filter(pk=doc).exists()
        assert client_for(admin).delete(f"{TASKS}/{task.pk}/attachments/{doc}").status_code == 404

    def test_detach_is_owner_only(self, admin, bob, library_admin, project):
        task = services.create_task(admin, project_id=project.pk, title="t")
        doc = self.provisional(admin)
        client_for(admin).patch(f"{TASKS}/{task.pk}", {"document_ids": [doc]}, format="json")
        assert client_for(bob).delete(f"{TASKS}/{task.pk}/attachments/{doc}").status_code == 404
        assert client_for(library_admin).delete(f"{TASKS}/{task.pk}/attachments/{doc}").status_code == 403
        assert task.documents.count() == 1

    def test_deleting_a_task_keeps_nothing_dangling(self, admin, project):
        task = services.create_task(admin, project_id=project.pk, title="t")
        doc = self.provisional(admin)
        client_for(admin).patch(f"{TASKS}/{task.pk}", {"document_ids": [doc]}, format="json")
        assert client_for(admin).delete(f"{TASKS}/{task.pk}").status_code == 204
        from apps.tasks.models import TaskAttachment

        assert TaskAttachment.objects.count() == 0

    def test_the_owner_downloads_an_attachment_other_readers_cannot(self, admin, bob, project):
        task = services.create_task(admin, project_id=project.pk, title="t")
        doc = self.provisional(admin)
        client_for(admin).patch(f"{TASKS}/{task.pk}", {"document_ids": [doc]}, format="json")
        assert client_for(admin).get(f"/api/v1/documents/{doc}/file").status_code == 200
        assert client_for(bob).get(f"/api/v1/documents/{doc}/file").status_code == 404

    def test_services_attach_only_my_own_uploads(self, admin, bob, project):
        task = services.create_task(admin, project_id=project.pk, title="t")
        with pytest.raises(services.TaskError) as error:
            services.attach_documents(admin, task, [self.provisional(bob)])
        assert error.value.code == "document_not_found"
