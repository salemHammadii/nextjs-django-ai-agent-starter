"""Deleting documents safely: is anything still using it, and the blob/index cleanup.

Other apps attach documents with a foreign key (`Book.document`,
`TaskAttachment.document`...). The documents app must not know them one by one,
so `is_attached` walks Django's reverse relations: a new app that points at
`Document` is taken into account automatically.
"""
from __future__ import annotations

import logging

from django.db import transaction

from apps.documents import search, storage
from apps.documents.models import Document

logger = logging.getLogger(__name__)

# Reverse relations that belong to the document itself, not to an "attachment".
_OWN_RELATIONS = {"chunks"}


def is_attached(document: Document) -> bool:
    """True when another object (a book, a task...) still points at this document."""
    for relation in Document._meta.related_objects:
        if relation.get_accessor_name() in _OWN_RELATIONS:
            continue
        if relation.related_model._default_manager.filter(**{relation.field.name: document.pk}).exists():
            return True
    return False


def delete_document(document: Document) -> None:
    """Delete the row now; the blob and the search entry after the transaction commits.

    Doing the irreversible part (removing a file) in `on_commit` means a rollback
    never leaves a row pointing at a deleted file. Blobs are content-addressed and
    shared, so the file only goes when no other row uses its key.
    """
    key, document_id = document.storage_key, document.pk
    document.delete()

    def cleanup() -> None:
        search.remove_from_index(document_id)
        if not Document.objects.filter(storage_key=key).exists():
            storage.delete(key)

    transaction.on_commit(cleanup)


def delete_if_unattached(document: Document | None) -> bool:
    """Delete `document` unless something still uses it. Returns True when deleted."""
    if document is None or is_attached(document):
        return False
    delete_document(document)
    return True
