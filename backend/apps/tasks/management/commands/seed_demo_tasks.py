"""Demo projects and tasks for admin and bob (each sees only their own).

Idempotent. Run `seed_demo_users` first.
    uv run python manage.py seed_demo_tasks
"""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from apps.tasks.models import Project, Task
from apps.tasks.services import set_status

DEMO = {
    "admin": {
        "Learn the stack": [
            ("Read the architecture doc", "DONE", -3),
            ("Run docker compose up", "DONE", -2),
            ("Chat with the assistant", "DOING", 1),
            ("Write my first MCP tool", "TODO", 7),
        ],
        "Side project": [("Pick a business domain", "TODO", 14), ("Sketch the data model", "TODO", 21)],
    },
    "bob": {"Bob's private list": [("Buy coffee", "TODO", 0), ("Review a pull request", "DOING", 2)]},
}


class Command(BaseCommand):
    help = "Create demo projects and tasks for admin and bob."

    def handle(self, *args, **options):
        User = get_user_model()
        for username, projects in DEMO.items():
            user = User.objects.filter(username=username).first()
            if user is None:
                self.stdout.write(f"skipped {username}: run seed_demo_users first")
                continue
            for name, tasks in projects.items():
                project, _ = Project.objects.get_or_create(owner=user, name=name)
                for title, status, offset in tasks:
                    task, created = Task.objects.get_or_create(
                        project=project, title=title, defaults={"due_date": date.today() + timedelta(days=offset)}
                    )
                    if created and status != Task.Status.TODO:
                        set_status(user, task.pk, status)
        self.stdout.write(f"{Project.objects.count()} projects, {Task.objects.count()} tasks")
