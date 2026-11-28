"""The LDAP flag must remove the backend from the list, not just its config."""
from django.conf import settings

from config.settings.base import build_authentication_backends

LDAP_BACKEND = "apps.users.ldap_backend.DirectoryLDAPBackend"


def test_ldap_backend_absent_when_disabled():
    assert LDAP_BACKEND not in build_authentication_backends(False)


def test_ldap_backend_first_when_enabled():
    backends = build_authentication_backends(True)
    assert backends[0] == LDAP_BACKEND
    assert "apps.users.backends.EmailOrUsernameBackend" in backends


def test_ldap_is_off_in_the_test_settings():
    assert settings.LDAP_AUTH_ENABLED is False
    assert LDAP_BACKEND not in settings.AUTHENTICATION_BACKENDS
