"""Create the demo accounts used by the README and the tests.

Idempotent: re-running updates the password and the role instead of failing.
    uv run python manage.py seed_demo_users
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from apps.users.roles import ADMIN, READER, assign_role

DEMO_USERS = [
    # username, e-mail, password, role (None = no group), is_superuser
    ("admin", "admin@example.com", "Student12345", ADMIN, False),  # a NORMAL user named admin (not the Django superuser)
    ("librarian", "librarian@example.com", "Student12345", ADMIN, False),
    ("bob", "bob@example.com", "Student12345", READER, False),
    ("root", "root@example.com", "Root12345", None, True),  # the Django superuser: /admin/ only (the API refuses it)
]


class Command(BaseCommand):
    help = "Create or update the demo users (admin, librarian: group admin; bob: group reader; root: superuser)."

    def handle(self, *args, **options):
        User = get_user_model()
        for username, email, password, role, superuser in DEMO_USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": email, "is_superuser": superuser, "is_staff": superuser},
            )
            user.set_password(password)
            user.save()
            if role:
                assign_role(user, role)
            self.stdout.write(f"{'created' if created else 'updated'}: {username}" + (f" ({role})" if role else ""))
