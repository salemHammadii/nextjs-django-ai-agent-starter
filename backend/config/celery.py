"""Celery app: Redis broker, tasks.py discovered in every installed app."""
from __future__ import annotations

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("starter")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
