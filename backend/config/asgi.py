"""ASGI entrypoint. Django runs natively under ASGI (uvicorn).

Streaming relays (the chat gateway, lot 2) MUST be async views: under ASGI,
Django consumes a synchronous generator entirely before sending a byte.
"""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", os.getenv("DJANGO_SETTINGS_MODULE", "config.settings.prod"))
application = get_asgi_application()
