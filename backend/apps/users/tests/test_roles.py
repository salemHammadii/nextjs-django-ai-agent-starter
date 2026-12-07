"""Two roles, carried by groups: admin and reader (superusers count as admin)."""
import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.core.management import call_command

from apps.users.roles import ADMIN, READER, assign_role, is_library_admin, role_of

pytestmark = pytest.mark.django_db


def test_the_migration_created_both_groups():
    assert set(Group.objects.filter(name__in=[ADMIN, READER]).values_list("name", flat=True)) == {ADMIN, READER}


def test_role_of(make_user):
    assert role_of(make_user("a", role=ADMIN)) == ADMIN
    assert role_of(make_user("r", role=READER)) == READER
    assert role_of(make_user("nobody")) == READER  # no group: the safe default
    assert role_of(make_user("root", is_superuser=True)) == ADMIN


def test_anonymous_is_nobody():
    assert not is_library_admin(AnonymousUser())
    assert not is_library_admin(None)


def test_assign_role_replaces_the_other_role(make_user):
    user = make_user("x", role=ADMIN)
    assign_role(user, READER)
    assert sorted(user.groups.values_list("name", flat=True)) == [READER]


def test_me_exposes_role_and_groups(make_user, client_for):
    body = client_for(make_user("lib", role=ADMIN)).get("/api/v1/auth/me").json()
    assert body["role"] == "admin" and body["groups"] == ["admin"]
    body = client_for(make_user("bob", role=READER)).get("/api/v1/auth/me").json()
    assert body["role"] == "reader" and body["groups"] == ["reader"]


def test_seed_demo_users_assigns_roles_and_is_idempotent(client_for):
    call_command("seed_demo_users")
    call_command("seed_demo_users")
    from django.contrib.auth import get_user_model

    users = {u.username: u for u in get_user_model().objects.all()}
    assert role_of(users["admin"]) == ADMIN and role_of(users["librarian"]) == ADMIN
    assert role_of(users["bob"]) == READER and users["bob"].groups.count() == 1
    assert users["root"].is_superuser and users["admin"].check_password("Student12345")
