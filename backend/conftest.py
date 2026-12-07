"""Shared pytest fixtures.

The tests run on PostgreSQL (pgvector): export DATABASE_URL first. pytest-django
creates a throw-away `test_<name>` database next to yours and drops it afterwards,
so your data is never touched. `make test-backend` does it all.
"""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.users.roles import ADMIN, READER, assign_role


@pytest.fixture(autouse=True)
def isolated_storage(settings, tmp_path):
    """Every test writes to its own folder, never into the repo."""
    settings.STORAGE_ROOT = str(tmp_path / "storage")
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.TYPESENSE_ENABLED = False


@pytest.fixture(scope="session", autouse=True)
def fast_password_hashing():
    """Real password hashing is deliberately slow: it would dominate a suite that creates many users."""
    from django.conf import settings

    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def commit_immediately(monkeypatch):
    """`transaction.on_commit` never fires inside a test transaction: run callbacks at once."""
    monkeypatch.setattr("django.db.transaction.on_commit", lambda callback, *a, **k: callback())


@pytest.fixture
def make_user(db):
    """`make_user("bob", role="reader")`; no role = a signed-in user with no group (= reader)."""

    def _make(username="admin", role=None, **extra):
        user = get_user_model().objects.create_user(username=username, email=f"{username}@example.com", password="x", **extra)
        if role:
            assign_role(user, role)
        return user

    return _make


@pytest.fixture
def admin(make_user):
    """A plain user named admin (no group): a READER. Kept for the many tests that just need "a user"."""
    return make_user("admin")


@pytest.fixture
def bob(make_user):
    return make_user("bob")


@pytest.fixture
def library_admin(make_user):
    return make_user("librarian", role=ADMIN)


@pytest.fixture
def reader(make_user):
    return make_user("reader", role=READER)


@pytest.fixture
def client_for():
    def _client(user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    return _client
