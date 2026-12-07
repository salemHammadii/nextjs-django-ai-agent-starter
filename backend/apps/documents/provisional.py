"""Provisional uploads: a file sent BEFORE the object that will own it.

A form uploads its file first (`POST /documents` with `provisional=1`), then sends
the book or the task that attaches it. Between the two, anything can fail: the
server refuses the form, the tab is closed, an agent run is interrupted. So
consistency never depends on the client:

1. the upload is PROVISIONAL: `expires_at` is set;
2. the server makes it permanent INSIDE the transaction that creates/updates the
   attaching object (`confirm`);
3. whatever is still provisional after its deadline is purged (`purge_expired`).

Cleaning up from the browser (`DELETE /documents/<id>?provisional=1`) is only an
accelerator: it can never delete a confirmed document.

THE RULE: a document id received from a client (JSON body, form, MCP tool
argument) is NOT an authorisation. `attachable_document` is the ONLY way to turn
such an id into a `Document`. Never write `Document.objects.get(pk=client_id)`.

Scheduling: this starter does NOT run Celery beat. Call the purge yourself:
`uv run python manage.py purge_provisional_documents` (from cron, for example), or
add `documents.purge_provisional` to a beat schedule once you run one.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.documents import lifecycle
from apps.documents.models import Document

logger = logging.getLogger(__name__)


def new_deadline(now=None):
    """Purge date of a provisional upload made now."""
    return (now or timezone.now()) + timedelta(hours=settings.DOCUMENT_PROVISIONAL_TTL_HOURS)


def attachable_document(user, document_id) -> Document | None:
    """The document `user` may attach to something: one of THEIR OWN uploads.

    Returns None for an unknown id, a malformed id or somebody else's document:
    the caller answers "document not found" without revealing that the id exists.
    """
    if not document_id or user is None or not getattr(user, "is_authenticated", False):
        return None
    try:
        return Document.objects.filter(pk=document_id, owner=user).first()
    except (ValidationError, ValueError, TypeError):  # malformed UUID
        return None


def confirm(document: Document) -> None:
    """Make the upload permanent. Call it in the transaction of the attaching object."""
    if document.expires_at is None:
        return
    document.expires_at = None
    document.save(update_fields=["expires_at", "updated_at"])


def abandon(user, document_id) -> bool:
    """The form was cancelled: delete a PROVISIONAL upload of `user`.

    A confirmed document is never touched (returns False): the client can be wrong
    or hostile, so "abandon" only ever cleans what is still provisional.
    """
    document = attachable_document(user, document_id)
    if document is None or not document.is_provisional or lifecycle.is_attached(document):
        return False
    lifecycle.delete_document(document)
    return True


def expired_documents(now=None):
    """Provisional uploads past their deadline."""
    return Document.objects.filter(expires_at__lt=now or timezone.now())


def purge_expired(now=None) -> int:
    """Delete expired provisional uploads that nothing uses; returns how many.

    `confirm` already clears `expires_at`, so an attached document is never
    selected. The `is_attached` check is a second safety net for a bug elsewhere.
    """
    purged = 0
    for document in expired_documents(now).iterator():
        if lifecycle.delete_if_unattached(document):
            purged += 1
    if purged:
        logger.info("Purged %s expired provisional document(s)", purged)
    return purged
