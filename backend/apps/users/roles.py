"""Roles of the starter: exactly two, carried by Django groups.

- `admin`  : manages the library catalogue (books and their documents) and can
             read every task. Superusers always count as admin.
- `reader` : everybody else. Browses and searches the catalogue, borrows and
             returns books, manages their own tasks.

A signed-in user who belongs to no group is a reader: the safe default. The
groups are created by the data migration `users.0002_role_groups` (and again,
idempotently, by `seed_demo_users`).

ONE place decides who is an admin: `is_library_admin`. Views, services, the
document ACL and (later) the agent tools all call it.
"""
from __future__ import annotations

ADMIN = "admin"
READER = "reader"
ROLES = (ADMIN, READER)


def is_library_admin(user) -> bool:
    """True for a signed-in superuser or a member of the `admin` group."""
    if not getattr(user, "is_authenticated", False):
        return False
    return bool(user.is_superuser or user.groups.filter(name=ADMIN).exists())


def role_of(user) -> str:
    """`"admin"` or `"reader"`: the role exposed by `/auth/me`."""
    return ADMIN if is_library_admin(user) else READER


def ensure_role_groups() -> None:
    """Create the two groups when missing (safe to call many times)."""
    from django.contrib.auth.models import Group

    for name in ROLES:
        Group.objects.get_or_create(name=name)


def assign_role(user, role: str) -> None:
    """Put `user` in exactly one role group (replaces the other one)."""
    from django.contrib.auth.models import Group

    ensure_role_groups()
    user.groups.remove(*Group.objects.filter(name__in=ROLES).exclude(name=role))
    user.groups.add(Group.objects.get(name=role))
