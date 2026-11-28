"""Cross-cutting views."""

from django.http import JsonResponse


def health(_request):
    """Liveness probe: proves Django is loaded, without touching the DB or auth."""
    return JsonResponse({"status": "ok"})
