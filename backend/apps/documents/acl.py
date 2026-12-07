"""Who can see which document: ONE source of authorisation.

A user sees a document when ANY of these is true:

1. they own it (they uploaded it);
2. it is attached to a BOOK: the catalogue is public to every signed-in user;
3. it is attached to a TASK they can see (their own tasks; admins see all tasks);
4. they are a superuser (Django's all-powerful account).

Django is the ONLY authority: every Typesense hit is re-checked against the
database before being served, and the front never talks to Typesense. Views,
search and the file download all call `visible_documents` and nothing else.

Rule 2 and 3 are expressed through the REVERSE names of the foreign keys
(`books`, `task_attachments`), so this module imports neither app at load time.
Extending this (sharing, teams, rights inherited from a parent object) is a good
exercise: change `visible_documents` and nothing else.
"""
from django.db.models import Q

from apps.documents.models import Document


def visible_documents(user):
    """Queryset of the documents `user` may see."""
    if not getattr(user, "is_authenticated", False):
        return Document.objects.none()
    if user.is_superuser:
        return Document.objects.all()

    # Imported here: apps.tasks imports apps.documents (circular at module level).
    from apps.tasks.services import visible_tasks

    allowed = Q(owner=user) | Q(books__isnull=False) | Q(task_attachments__task__in=visible_tasks(user))
    # The joins above can repeat a row (a document attached twice): distinct.
    return Document.objects.filter(allowed).distinct()

