"""Task business rules, in ONE place (the REST views and your agent tools share them).

Rules never trust the caller: `user` comes from the authenticated request (or from
the identity Django stamped on the agent run), never from a model-chosen argument.
Ownership is enforced HERE, not in the UI: a project that is not yours simply
does not exist for you.
"""
from __future__ import annotations

from datetime import date

from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.tasks.models import Project, Task


class TaskError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def visible_projects(user) -> QuerySet[Project]:
    return Project.objects.filter(owner=user)


def visible_tasks(user) -> QuerySet[Task]:
    return Task.objects.filter(project__owner=user).select_related("project")


def search_tasks(user, *, project=None, status: str = "", query: str = "") -> QuerySet[Task]:
    tasks = visible_tasks(user)
    if project:
        tasks = tasks.filter(project_id=project)
    if status:
        tasks = tasks.filter(status=status)
    if query.strip():
        tasks = tasks.filter(Q(title__icontains=query.strip()) | Q(description__icontains=query.strip()))
    return tasks


def create_task(user, *, project_id, title: str, description: str = "", due_date: date | None = None) -> Task:
    project = visible_projects(user).filter(pk=project_id).first()
    if project is None:
        raise TaskError("project_not_found", "This project does not exist.")
    if not title.strip():
        raise TaskError("title_required", "A task needs a title.")
    return Task.objects.create(project=project, title=title.strip(), description=description, due_date=due_date)


def set_status(user, task_id, status: str) -> Task:
    task = visible_tasks(user).filter(pk=task_id).first()
    if task is None:
        raise TaskError("task_not_found", "This task does not exist.")
    if status not in Task.Status.values:
        raise TaskError("invalid_status", f"Status must be one of {', '.join(Task.Status.values)}.")
    task.status = status
    task.completed_at = timezone.now() if status == Task.Status.DONE else None
    task.save(update_fields=["status", "completed_at", "updated_at"])
    return task
