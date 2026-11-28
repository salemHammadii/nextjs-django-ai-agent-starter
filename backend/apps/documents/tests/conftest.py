import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient


@pytest.fixture(autouse=True)
def isolated_storage(settings, tmp_path):
    """Every test writes to its own folder, never into the repo."""
    settings.STORAGE_ROOT = str(tmp_path / "storage")
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.TYPESENSE_ENABLED = False


@pytest.fixture
def make_user(db):
    def _make(username="admin", **extra):
        return get_user_model().objects.create_user(username=username, email=f"{username}@example.com", password="x", **extra)

    return _make


@pytest.fixture
def admin(make_user):
    return make_user("admin")


@pytest.fixture
def bob(make_user):
    return make_user("bob")


@pytest.fixture
def client_for():
    def _client(user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    return _client


@pytest.fixture(autouse=True)
def commit_immediately(monkeypatch):
    """`transaction.on_commit` never fires inside a test transaction: run callbacks at once."""
    monkeypatch.setattr("apps.documents.tasks.transaction.on_commit", lambda callback: callback())
