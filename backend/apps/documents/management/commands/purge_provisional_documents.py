"""Delete expired provisional uploads (files sent but never attached).

The starter runs no Celery beat, so schedule this yourself (cron, a CI job...):
    uv run python manage.py purge_provisional_documents
"""
from django.core.management.base import BaseCommand

from apps.documents.provisional import purge_expired


class Command(BaseCommand):
    help = "Delete provisional documents whose deadline has passed and that nothing uses."

    def handle(self, *args, **options):
        self.stdout.write(f"{purge_expired()} provisional document(s) purged")
