from rest_framework import serializers

from apps.tasks import services
from apps.tasks.models import Project, Task


class ProjectSerializer(serializers.ModelSerializer):
    task_count = serializers.IntegerField(read_only=True)
    open_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Project
        fields = ("id", "name", "description", "task_count", "open_count", "created_at")
        read_only_fields = ("id", "task_count", "open_count", "created_at")


class TaskSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = Task
        fields = ("id", "project", "project_name", "title", "description", "status", "due_date", "completed_at", "created_at")
        read_only_fields = ("id", "completed_at", "created_at")

    def validate_project(self, project):
        """A project that is not yours is reported as unknown (never "forbidden")."""
        user = self.context["request"].user
        if not services.visible_projects(user).filter(pk=project.pk).exists():
            raise serializers.ValidationError("This project does not exist.", code="project_not_found")
        return project
