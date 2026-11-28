from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.library import services
from apps.library.serializers import BookSerializer, LoanSerializer
from apps.library.services import LibraryError

# Business rule -> HTTP status.
ERROR_STATUS = {
    "book_not_found": status.HTTP_404_NOT_FOUND,
    "loan_not_found": status.HTTP_404_NOT_FOUND,
    "already_borrowed": status.HTTP_409_CONFLICT,
    "no_copy_left": status.HTTP_409_CONFLICT,
    "already_returned": status.HTTP_409_CONFLICT,
}


def library_error_response(exc: LibraryError) -> Response:
    return Response({"error": exc.message, "code": exc.code}, status=ERROR_STATUS.get(exc.code, status.HTTP_400_BAD_REQUEST))


class StaffWritesOnly(BasePermission):
    """Everybody signed in can read the catalogue; only staff can change it."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.method in SAFE_METHODS or request.user.is_staff


class BookViewSet(viewsets.ModelViewSet):
    """GET /library/books?q=&available=1 · staff: POST/PATCH/DELETE · POST /library/books/<id>/borrow"""

    serializer_class = BookSerializer
    permission_classes = [StaffWritesOnly]

    def get_queryset(self):
        params = self.request.query_params
        return services.search_books(params.get("q", ""), params.get("available") in ("1", "true"))

    def get_permissions(self):
        # Borrowing is open to every signed-in user, not only staff.
        return [IsAuthenticated()] if self.action == "borrow" else super().get_permissions()

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        # Re-read through the annotated queryset so the answer carries `available`.
        response.data = BookSerializer(services.books_with_availability().get(pk=response.data["id"])).data
        return response

    @action(detail=True, methods=["post"])
    def borrow(self, request, pk=None):
        try:
            loan = services.borrow_book(request.user, pk)
        except LibraryError as exc:
            return library_error_response(exc)
        return Response(LoanSerializer(loan).data, status=status.HTTP_201_CREATED)


class LoanViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /library/loans?active=1 · POST /library/loans/<id>/return"""

    serializer_class = LoanSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        loans = services.visible_loans(self.request.user)
        return loans.filter(returned_at__isnull=True) if self.request.query_params.get("active") in ("1", "true") else loans

    @action(detail=True, methods=["post"], url_path="return")
    def return_book(self, request, pk=None):
        try:
            loan = services.return_loan(request.user, pk)
        except LibraryError as exc:
            return library_error_response(exc)
        return Response(LoanSerializer(loan).data)
