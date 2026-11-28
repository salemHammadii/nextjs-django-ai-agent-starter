"""Create the demo accounts used by the README and the tests.

Idempotent: re-running updates the password instead of failing.
    uv run python manage.py seed_demo_users
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

DEMO_USERS = [
    # username, e-mail, password, is_superuser, is_staff
    ("admin", "admin@example.com", "Student12345", False, False),  # a NORMAL user named admin (not the Django superuser)
    ("bob", "bob@example.com", "Student12345", False, False),
    # Staff but NOT superuser: may manage the library catalogue through the API.
    ("librarian", "librarian@example.com", "Student12345", False, True),
    ("root", "root@example.com", "Root12345", True, True),  # the Django superuser: /admin/ only (the API refuses it)
]


class Command(BaseCommand):
    help = "Create or update the demo users (admin, bob, librarian, root)."

    def handle(self, *args, **options):
        User = get_user_model()
        for username, email, password, superuser, staff in DEMO_USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": email, "is_superuser": superuser, "is_staff": staff},
            )
            user.set_password(password)
            user.save()
            self.stdout.write(f"{'created' if created else 'updated'}: {username}")
