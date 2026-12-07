"""DRF permission classes built on `apps.users.roles`."""
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.users.roles import is_library_admin


class IsLibraryAdmin(BasePermission):
    """Only admins (group `admin` or superuser)."""

    def has_permission(self, request, view):
        return is_library_admin(request.user)


class IsLibraryAdminOrReadOnly(BasePermission):
    """Every signed-in user may read; only admins may write."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.method in SAFE_METHODS or is_library_admin(request.user)
