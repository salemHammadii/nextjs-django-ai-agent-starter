"""Shared abstract base model."""

import uuid

from django.db import models


class TimeStampedModel(models.Model):
    """Abstract base: opaque UUID primary key + created/updated timestamps.

    Why UUID: prevents ID enumeration, safe to expose in public APIs.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ["-created_at"]
