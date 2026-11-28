"""EnvelopePagination: {count, next, previous, results}."""

from django.core.paginator import EmptyPage
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


def _get_page_size(request, default=20, max_size=100):
    """Explicit page_size: an integer in [1, max_size], else 400.

    No more silent clamping: a client asking `page_size=200` used to receive 100
    without knowing it. The front must know when its bound was ignored.
    """
    raw = request.query_params.get("page_size") or request.query_params.get("pageSize")
    if raw is None:
        return default
    try:
        size = int(raw)
    except (TypeError, ValueError):
        raise ValidationError(detail=f"page_size must be an integer (1 to {max_size}).", code="invalid_page_size") from None
    if size < 1 or size > max_size:
        raise ValidationError(detail=f"page_size out of bounds (1 to {max_size}).", code="invalid_page_size")
    return size


class _EmptyPage:
    """Shim for an out-of-range page: same links (all None), real count."""

    def __init__(self, paginator):
        self.paginator = paginator
        self.object_list = []

    def has_next(self):
        return False

    def has_previous(self):
        return False


class EnvelopePagination(PageNumberPagination):
    """The standard envelope the frontend expects."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_page_size(self, request):
        return _get_page_size(request, self.page_size, self.max_page_size)

    def paginate_queryset(self, queryset, request, view=None):
        # Out-of-range page (e.g. ?page=2 with a single object): an empty envelope
        # with the real count rather than a 404, otherwise the front table stays
        # empty although objects exist. Invalid numbers ("abc") stay 404 (client error).
        page_size = self.get_page_size(request)
        if not page_size:
            return None
        paginator = self.django_paginator_class(queryset, page_size)
        page_number = request.query_params.get(self.page_query_param, 1)
        if page_number in self.last_page_strings:
            page_number = paginator.num_pages
        try:
            self.page = paginator.page(page_number)
        except EmptyPage:
            self.page = _EmptyPage(paginator)
        except Exception as exc:  # PageNotAnInteger and others: DRF 404
            raise NotFound(self.invalid_page_message) from exc
        if paginator.num_pages > 1 and self.template is not None:
            self.display_page_controls = True
        self.request = request
        return list(self.page.object_list)

    def get_paginated_response(self, data):
        return Response(
            {"count": self.page.paginator.count, "next": self.get_next_link(), "previous": self.get_previous_link(), "results": data}
        )

    def get_paginated_response_schema(self, schema):
        return {
            "type": "object",
            "properties": {
                "count": {"type": "integer"},
                "next": {"type": "string", "nullable": True, "format": "uri"},
                "previous": {"type": "string", "nullable": True, "format": "uri"},
                "results": schema,
            },
        }
