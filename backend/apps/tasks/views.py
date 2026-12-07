from django.db import transaction
from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response

from apps.tasks import services
from apps.tasks.models import Task
from apps.tasks.serializers import ProjectSerializer, TaskSerializer

ERROR_STATUS = {
    "task_not_found": status.HTTP_404_NOT_FOUND,
    "attachment_not_found": status.HTTP_404_NOT_FOUND,
    "project_not_found": status.HTTP_404_NOT_FOUND,
}


def task_error_response(exc: services.TaskError) -> Response:
    return Response({"error": exc.message, "code": exc.code}, status=ERROR_STATUS.get(exc.code, status.HTTP_400_BAD_REQUEST))


class OwnerWritesOnly(BasePermission):
    """Signed-in users read what they can see; only the OWNER changes it.

    Library admins can read every project and task (`services.visible_*`) but a
    write on somebody else's object is a 403: they were allowed to see it, so
    pretending it does not exist would be a lie.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        project = getattr(obj, "project", obj)
        return request.method in SAFE_METHODS or project.owner_id == request.user.pk


class ProjectViewSet(viewsets.ModelViewSet):
    """Your projects (admins: all, read-only). GET/POST /tasks/projects, GET/PATCH/DELETE /tasks/projects/<id>."""

    serializer_class = ProjectSerializer
    permission_classes = [OwnerWritesOnly]

    def get_queryset(self):
        return (
            services.visible_projects(self.request.user)
            .select_related("owner")
            .annotate(task_count=Count("tasks"), open_count=Count("tasks", filter=~Q(tasks__status=Task.Status.DONE)))
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class TaskViewSet(viewsets.ModelViewSet):
    """Tasks of your projects (admins: all, read-only).

    Filters: ?project=<id>&status=TODO|DOING|DONE&q=text
    Files: send `document_ids` (provisional uploads) on create/update;
    DELETE /tasks/items/<id>/attachments/<document_id> detaches one.
    """

    serializer_class = TaskSerializer
    permission_classes = [OwnerWritesOnly]

    def get_queryset(self):
        params = self.request.query_params
        return services.search_tasks(
            self.request.user, project=params.get("project"), status=params.get("status", ""), query=params.get("q", "")
        )

    def _answer(self, task_id) -> Response:
        return Response(self.get_serializer(services.visible_tasks(self.request.user).get(pk=task_id)).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ids = serializer.validated_data.pop("document_ids", [])
        try:
            with transaction.atomic():
                task = serializer.save()
                services.attach_documents(request.user, task, ids)
        except services.TaskError as exc:
            return task_error_response(exc)
        return Response(self._answer(task.pk).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        task = self.get_object()
        # A status change goes through the service so `completed_at` stays consistent.
        new_status = request.data.get("status")
        if new_status is not None and new_status != task.status:
            try:
                services.set_status(request.user, task.pk, new_status)
            except services.TaskError as exc:
                return task_error_response(exc)
        remaining = {key: value for key, value in request.data.items() if key != "status"}
        serializer = self.get_serializer(self.get_object(), data=remaining, partial=partial)
        serializer.is_valid(raise_exception=True)
        ids = serializer.validated_data.pop("document_ids", [])
        try:
            with transaction.atomic():
                serializer.save()
                services.attach_documents(request.user, task, ids)
        except services.TaskError as exc:
            return task_error_response(exc)
        return self._answer(task.pk)

    @action(detail=True, methods=["delete"], url_path=r"attachments/(?P<document_id>[0-9a-f-]+)")
    def detach(self, request, pk=None, document_id=None):
        """Detach one document (it is deleted too when nothing else uses it)."""
        self.get_object()  # 404 if invisible, 403 if somebody else's
        try:
            services.detach_document(request.user, pk, document_id)
        except services.TaskError as exc:
            return task_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)
