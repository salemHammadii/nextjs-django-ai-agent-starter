from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.library import services
from apps.library.serializers import BookSerializer, LoanSerializer
from apps.library.services import LibraryError
from apps.users.permissions import IsLibraryAdminOrReadOnly

# Business rule -> HTTP status.
ERROR_STATUS = {
    "book_not_found": status.HTTP_404_NOT_FOUND,
    "loan_not_found": status.HTTP_404_NOT_FOUND,
    "already_borrowed": status.HTTP_409_CONFLICT,
    "no_copy_left": status.HTTP_409_CONFLICT,
    "already_returned": status.HTTP_409_CONFLICT,
    "book_has_loans": status.HTTP_409_CONFLICT,
    "forbidden": status.HTTP_403_FORBIDDEN,
    "document_not_found": status.HTTP_400_BAD_REQUEST,
}


def library_error_response(exc: LibraryError) -> Response:
    return Response({"error": exc.message, "code": exc.code}, status=ERROR_STATUS.get(exc.code, status.HTTP_400_BAD_REQUEST))


class BookViewSet(viewsets.ModelViewSet):
    """The catalogue.

    Readers and admins: GET /library/books?q=&available=1, GET /library/books/<id>,
    POST /library/books/<id>/borrow.
    Admins only: POST /library/books, PATCH|PUT|DELETE /library/books/<id>.
    The writes go through `services` (same rules for the agent).
    """

    serializer_class = BookSerializer
    permission_classes = [IsLibraryAdminOrReadOnly]

    def get_queryset(self):
        params = self.request.query_params
        return services.search_books(params.get("q", ""), params.get("available") in ("1", "true"))

    def get_permissions(self):
        # Borrowing is open to every signed-in user, not only admins.
        return [IsAuthenticated()] if self.action == "borrow" else super().get_permissions()

    def _present(self, book_id) -> Response:
        """Re-read through the annotated queryset so the answer carries `available`."""
        return Response(BookSerializer(services.books_with_availability().get(pk=book_id)).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            book = services.create_book(request.user, **serializer.validated_data)
        except LibraryError as exc:
            return library_error_response(exc)
        response = self._present(book.pk)
        response.status_code = status.HTTP_201_CREATED
        return response

    def update(self, request, *args, **kwargs):
        book = self.get_object()
        serializer = self.get_serializer(book, data=request.data, partial=kwargs.get("partial", False))
        serializer.is_valid(raise_exception=True)
        try:
            services.update_book(request.user, book.pk, **serializer.validated_data)
        except LibraryError as exc:
            return library_error_response(exc)
        return self._present(book.pk)

    def destroy(self, request, *args, **kwargs):
        try:
            services.delete_book(request.user, self.get_object().pk)
        except LibraryError as exc:
            return library_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)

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
