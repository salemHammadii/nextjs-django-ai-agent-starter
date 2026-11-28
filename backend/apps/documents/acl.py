"""Who can see which document: ONE source of authorisation.

Rule of the starter: a document is visible by its owner and by superusers.
Django is the ONLY authority: every Typesense hit is re-checked against the
database before being served, and the front never talks to Typesense.

Extending this (sharing, teams, rights inherited from a parent object) is a
good exercise: change `visible_documents` and nothing else.
"""
from apps.documents.models import Document


def visible_documents(user):
    """Queryset of the documents `user` may see."""
    if not getattr(user, "is_authenticated", False):
        return Document.objects.none()
    if user.is_superuser:
        return Document.objects.all()
    return Document.objects.filter(owner=user)
