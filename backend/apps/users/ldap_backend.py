"""Optional LDAP / Active Directory backend (django-python3-ldap).

Only imported when `LDAP_AUTH_ENABLED=True` (see `config.settings.base`).
A bounded TCP pre-flight tells "directory down" (-> 503) apart from
"wrong password" (-> 401).
"""
import logging
import socket
import struct
from urllib.parse import urlparse

from django.conf import settings
from django.test.utils import override_settings
from django_python3_ldap.auth import LDAPBackend
from ldap3.core.exceptions import LDAPException

from .backends import LDAPUnavailable, UserModel, local_account

logger = logging.getLogger(__name__)


def _ldap_urls() -> list[str]:
    urls = getattr(settings, "LDAP_AUTH_URL", None) or []
    return urls if isinstance(urls, list) else [urls]


def _ldap_reachable() -> bool:
    timeout = getattr(settings, "LDAP_AUTH_CONNECT_TIMEOUT", 3) or 3
    for url in _ldap_urls():
        parsed = urlparse(url)
        if not parsed.hostname:
            continue
        port = parsed.port or (636 if parsed.scheme == "ldaps" else 389)
        try:
            with socket.create_connection((parsed.hostname, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


class DirectoryLDAPBackend(LDAPBackend):
    """Directory backend: local accounts win, outages are bounded."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = username or kwargs.get(UserModel.USERNAME_FIELD) or kwargs.get("email")
        if not identifier or password is None:
            return None
        identifier = identifier.strip()
        if not identifier or local_account(identifier) is not None:
            return None

        if not _ldap_reachable():
            logger.warning("LDAP unreachable (%s)", getattr(settings, "LDAP_AUTH_URL", "not configured"))
            raise LDAPUnavailable("LDAP unreachable")

        try:
            # django-python3-ldap reads ONE search base; try each configured base in order.
            bases = getattr(settings, "LDAP_AUTH_SEARCH_BASES", None) or [settings.LDAP_AUTH_SEARCH_BASE]
            for base in bases:
                with override_settings(LDAP_AUTH_SEARCH_BASE=base):
                    user = super().authenticate(request, username=identifier, password=password, **kwargs)
                if user is not None:
                    return user
            return None
        except (LDAPException, OSError, struct.error) as exc:
            logger.warning("LDAP error: %s", exc)
            raise LDAPUnavailable("LDAP error") from exc
