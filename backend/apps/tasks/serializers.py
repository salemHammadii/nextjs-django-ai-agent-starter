from rest_framework import serializers

from apps.documents.serializers import DocumentSummarySerializer
from apps.tasks import services
from apps.tasks.models import Project, Task


class ProjectSerializer(serializers.ModelSerializer):
    task_count = serializers.IntegerField(read_only=True)
    open_count = serializers.IntegerField(read_only=True)
    owner = serializers.CharField(source="owner.username", read_only=True)

    class Meta:
        model = Project
        fields = ("id", "name", "description", "owner", "task_count", "open_count", "created_at")
        read_only_fields = ("id", "owner", "task_count", "open_count", "created_at")


class TaskSerializer(serializers.ModelSerializer):
    """A task and its files.

    Reading: `attachments` = summaries of the attached documents.
    Writing: `document_ids` = ids of PROVISIONAL uploads of yours to attach (additive;
    to remove one, call DELETE /tasks/items/<id>/attachments/<document_id>).
    """

    project_name = serializers.CharField(source="project.name", read_only=True)
    attachments = DocumentSummarySerializer(many=True, read_only=True, source="documents")
    document_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)

    class Meta:
        model = Task
        fields = (
            "id",
            "project",
            "project_name",
            "title",
            "description",
            "status",
            "due_date",
            "completed_at",
            "created_at",
            "attachments",
            "document_ids",
        )
        read_only_fields = ("id", "completed_at", "created_at", "attachments")

    def validate_project(self, project):
        """A project that is not yours is reported as unknown (never "forbidden")."""
        user = self.context["request"].user
        if not services.managed_projects(user).filter(pk=project.pk).exists():
            raise serializers.ValidationError("This project does not exist.", code="project_not_found")
        return project
