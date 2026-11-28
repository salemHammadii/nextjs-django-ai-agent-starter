from rest_framework.routers import SimpleRouter

from apps.library.views import BookViewSet, LoanViewSet

router = SimpleRouter(trailing_slash=False)
router.register("library/books", BookViewSet, basename="library-book")
router.register("library/loans", LoanViewSet, basename="library-loan")

urlpatterns = router.urls
