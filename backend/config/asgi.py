"""ASGI entrypoint: Django runs natively under ASGI (uvicorn), inside a small Starlette app.

Why Starlette around Django?
- Static files. Under ASGI, Django serves NO static file by itself (`runserver` does, uvicorn
  does not, even with DEBUG=True): the admin would load without its CSS and JavaScript.
  `collectstatic` copies them into STATIC_ROOT and Starlette serves that folder under
  STATIC_URL (the ASGI equivalent of WhiteNoise, no extra dependency).
- Exercise 1 mounts the MCP server here, next to Django (see apps/mcp/server_example.py).

Streaming relays (the chat gateway) MUST be async views: under ASGI, Django consumes a
synchronous generator entirely before sending a byte.
"""
import os
from urllib.parse import urlparse

os.environ.setdefault("DJANGO_SETTINGS_MODULE", os.getenv("DJANGO_SETTINGS_MODULE", "config.settings.prod"))

from django.core.asgi import get_asgi_application  # noqa: E402

# Must come before any model import: it builds the app registry.
django_application = get_asgi_application()

from django.conf import settings  # noqa: E402
from starlette.applications import Starlette  # noqa: E402
from starlette.routing import Mount  # noqa: E402
from starlette.staticfiles import StaticFiles  # noqa: E402

static_prefix = urlparse(settings.STATIC_URL).path.rstrip("/") or "/static"

application = Starlette(
    debug=settings.DEBUG,
    routes=[
        # check_dir=False: the app starts even before the first `collectstatic` (files then 404).
        Mount(static_prefix, app=StaticFiles(directory=settings.STATIC_ROOT, check_dir=False), name="static"),
        # Exercise 1: mount the MCP server HERE, before Django's catch-all route.
        Mount("/", app=django_application),
    ],
)
