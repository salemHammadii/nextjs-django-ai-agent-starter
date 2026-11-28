"""Task rules and API: ownership is the whole security model here."""
import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.tasks import services
from apps.tasks.models import Project, Task

pytestmark = pytest.mark.django_db
PROJECTS, TASKS = "/api/v1/tasks/projects", "/api/v1/tasks/items"


@pytest.fixture
def admin(db):
    return get_user_model().objects.create_user(username="admin", email="a@example.com", password="x")


@pytest.fixture
def bob(db):
    return get_user_model().objects.create_user(username="bob", email="b@example.com", password="x")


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
