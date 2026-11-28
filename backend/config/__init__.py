"""Load the Celery app at Django start so `@shared_task` is discovered."""
from .celery import app as celery_app

__all__ = ("celery_app",)
