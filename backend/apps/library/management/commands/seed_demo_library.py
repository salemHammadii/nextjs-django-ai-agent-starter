"""Demo catalogue + one loan, so the Library page is not empty on day one.

Idempotent: re-running does not duplicate anything.
    uv run python manage.py seed_demo_library
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.library.models import Book, Loan

BOOKS = [
    # title, author, year, copies
    ("Designing Data-Intensive Applications", "Martin Kleppmann", 2017, 2),
    ("Fluent Python", "Luciano Ramalho", 2022, 1),
    ("Clean Architecture", "Robert C. Martin", 2017, 1),
    ("The Pragmatic Programmer", "Andrew Hunt, David Thomas", 2019, 3),
    ("Refactoring", "Martin Fowler", 2018, 1),
    ("Building Microservices", "Sam Newman", 2021, 2),
    ("Python Crash Course", "Eric Matthes", 2023, 2),
    ("Django for Professionals", "William S. Vincent", 2022, 1),
    ("Architecture Patterns with Python", "Harry Percival, Bob Gregory", 2020, 1),
    ("Staff Engineer", "Will Larson", 2021, 1),
]


class Command(BaseCommand):
    help = "Create a demo catalogue (10 books) and one loan for admin."

    def handle(self, *args, **options):
        for title, author, year, copies in BOOKS:
            Book.objects.get_or_create(title=title, defaults={"author": author, "year": year, "copies": copies})

        admin = get_user_model().objects.filter(username="admin").first()
        if admin is not None:
            book = Book.objects.get(title="Fluent Python")  # its single copy is now out
            now = timezone.now()
            Loan.objects.get_or_create(
                book=book, borrower=admin, returned_at=None, defaults={"borrowed_at": now, "due_at": now + timedelta(days=14)}
            )
        self.stdout.write(f"{Book.objects.count()} books in the catalogue")
