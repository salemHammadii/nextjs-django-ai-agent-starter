from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Project(TimeStampedModel):
    """A bag of tasks. Managed by its owner only (library admins may read it)."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="task_projects")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Task(TimeStampedModel):
    class Status(models.TextChoices):
        TODO = "TODO", "To do"
        DOING = "DOING", "In progress"
        DONE = "DONE", "Done"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.TODO)
    due_date = models.DateField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    # Files attached to the task, through `TaskAttachment`.
    documents = models.ManyToManyField("documents.Document", through="TaskAttachment", related_name="tasks")

    class Meta:
        ordering = ["status", "due_date", "-created_at"]

    def __str__(self) -> str:
        return self.title


class TaskAttachment(TimeStampedModel):
    """One document attached to one task (a task may have several).

    CASCADE on both sides: deleting the task or the document removes the link only.
    The reverse name `task_attachments` is what `apps/documents/acl.py` uses to let
    whoever can see the task see its documents.
    """

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="attachments")
    document = models.ForeignKey("documents.Document", on_delete=models.CASCADE, related_name="task_attachments")

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["task", "document"], name="one_attachment_per_task_and_document")]

    def __str__(self) -> str:
        return f"{self.task_id} <- {self.document_id}"
