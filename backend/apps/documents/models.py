from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Document(TimeStampedModel):
    """A file uploaded by a user.

    The database keeps a RELATIVE storage key, never a URL (a signed URL expires,
    a relative key survives a change of storage). The same bytes uploaded twice
    occupy the disk once (content-addressed key) but get one row per uploader.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"  # text extraction not done yet
        READY = "READY", "Ready"
        FAILED = "FAILED", "Failed"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=255)
    filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=127)
    size = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64, db_index=True)
    storage_key = models.CharField(max_length=255)

    # Filled by the Celery task `documents.process_document`.
    text = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error = models.CharField(max_length=255, blank=True)
    indexed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title
