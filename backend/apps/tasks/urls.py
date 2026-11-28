from rest_framework.routers import SimpleRouter

from apps.tasks.views import ProjectViewSet, TaskViewSet

router = SimpleRouter(trailing_slash=False)
router.register("tasks/projects", ProjectViewSet, basename="task-project")
router.register("tasks/items", TaskViewSet, basename="task-item")

urlpatterns = router.urls
