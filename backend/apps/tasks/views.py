from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.tasks import services
from apps.tasks.models import Task
from apps.tasks.serializers import ProjectSerializer, TaskSerializer


class ProjectViewSet(viewsets.ModelViewSet):
    """Your projects only. GET/POST /tasks/projects, GET/PATCH/DELETE /tasks/projects/<id>."""

    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return services.visible_projects(self.request.user).annotate(
            task_count=Count("tasks"), open_count=Count("tasks", filter=~Q(tasks__status=Task.Status.DONE))
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class TaskViewSet(viewsets.ModelViewSet):
    """Tasks of your projects. Filters: ?project=<id>&status=TODO|DOING|DONE&q=text"""

    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        params = self.request.query_params
        return services.search_tasks(
            self.request.user, project=params.get("project"), status=params.get("status", ""), query=params.get("q", "")
        )

    def partial_update(self, request, *args, **kwargs):
        # A status change goes through the service so `completed_at` stays consistent.
        task = self.get_object()
        new_status = request.data.get("status")
        if new_status is not None and new_status != task.status:
            try:
                services.set_status(request.user, task.pk, new_status)
            except services.TaskError as exc:
                return Response({"error": exc.message, "code": exc.code}, status=status.HTTP_400_BAD_REQUEST)
        remaining = {key: value for key, value in request.data.items() if key != "status"}
        serializer = self.get_serializer(self.get_object(), data=remaining, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
