"""Authentication backends.

`EmailOrUsernameBackend` handles local accounts. The optional directory
backend lives in `apps.users.ldap_backend` so that LDAP libraries are only
imported when `LDAP_AUTH_ENABLED=True`.

Collision rule (asymmetric on purpose): a local account (usable password) is
never authenticated by the directory; a directory account has an unusable
password so it can never be authenticated locally when the directory is down.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

UserModel = get_user_model()


class LDAPUnavailable(Exception):
    """LDAP is enabled but unreachable (DNS, refused connection, timeout)."""


def identifier_filter(identifier: str) -> Q:
    return Q(username__iexact=identifier) | Q(email__iexact=identifier)


def local_account(identifier: str):
    """The local row matching `identifier`, or None ("local" = usable password)."""
    user = UserModel.objects.filter(identifier_filter(identifier)).first()
    return user if user is not None and user.has_usable_password() else None


class EmailOrUsernameBackend(ModelBackend):
    """Case-insensitive e-mail OR username login, local accounts only."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = username or kwargs.get(UserModel.USERNAME_FIELD) or kwargs.get("email")
        if identifier is None or password is None:
            return None
        identifier = identifier.strip()
        if not identifier:
            return None

        user = UserModel.objects.filter(identifier_filter(identifier)).first()
        if user is None:
            UserModel().set_password(password)  # dummy hash: constant timing
            return None
        if not user.has_usable_password():
            return None
        if user.check_password(password):
            return user
        return None

    def user_can_authenticate(self, user):
        """Let inactive users through: the view answers with a dedicated 403."""
        return True
