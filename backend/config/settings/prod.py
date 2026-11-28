"""Production settings (hardened)."""
from decouple import config
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403

DEBUG = False

SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=True, cast=bool)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

CORS_ALLOW_ALL_ORIGINS = False
EMAIL_BACKEND = config("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")

# Behind a TLS-terminating reverse proxy, without this SECURE_SSL_REDIRECT loops.
if config("SECURE_PROXY_SSL_HEADER_ENABLED", default=True, cast=bool):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

_UNSAFE = "unsafe-dev-key-do-not-use-in-production-change-me"
if SECRET_KEY == _UNSAFE:  # type: ignore[name-defined]
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set in production.")
if JWT_SIGNING_KEY in (SECRET_KEY, _UNSAFE):  # type: ignore[name-defined]
    raise ImproperlyConfigured("JWT_SIGNING_KEY must be set and distinct from DJANGO_SECRET_KEY.")
if len((INTERNAL_TOKEN or "").strip()) < 32:  # type: ignore[name-defined]
    raise ImproperlyConfigured("INTERNAL_TOKEN must be at least 32 characters in production.")

# LDAP: never bind in clear text (the directory password would cross the network).
if LDAP_AUTH_ENABLED:  # type: ignore[name-defined]
    _urls = LDAP_AUTH_URL if isinstance(LDAP_AUTH_URL, list) else [LDAP_AUTH_URL]  # type: ignore[name-defined]
    if not (LDAP_AUTH_USE_TLS or all(str(u).lower().startswith("ldaps://") for u in _urls)):  # type: ignore[name-defined]
        raise ImproperlyConfigured("LDAP without TLS in production: use ldaps:// or LDAP_AUTH_USE_TLS=True.")
    if not LDAP_AUTH_VERIFY_CERT:  # type: ignore[name-defined]
        raise ImproperlyConfigured("LDAP_AUTH_VERIFY_CERT=False is forbidden in production.")

SIMPLE_JWT["SIGNING_KEY"] = JWT_SIGNING_KEY  # type: ignore[name-defined]
