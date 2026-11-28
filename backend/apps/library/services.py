"""Library business rules, in ONE place.

The REST views call these functions, and so will your agent tools (exercises 1-3).
That is the whole point: a rule such as "no copy left" lives here once, so an
action started by a human and one started by the agent can never disagree.

Rules never trust the caller: the user comes from the authenticated request (or
from the identity Django stamped on the agent run), never from an argument the
model could choose.
"""
from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.db.models import Count, F, Q, QuerySet
from django.utils import timezone

from apps.library.models import Book, Loan

DEFAULT_LOAN_DAYS = 14


class LibraryError(Exception):
    """A business rule refused the action. `code` is stable, `message` is for humans."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def books_with_availability() -> QuerySet[Book]:
    """Every book annotated with `available` = copies - copies currently out."""
    out = Count("loans", filter=Q(loans__returned_at__isnull=True))
    return Book.objects.annotate(on_loan=out).annotate(available=F("copies") - F("on_loan"))


def search_books(query: str = "", only_available: bool = False) -> QuerySet[Book]:
    books = books_with_availability()
    if query.strip():
        term = query.strip()
        books = books.filter(Q(title__icontains=term) | Q(author__icontains=term) | Q(isbn__icontains=term))
    if only_available:
        books = books.filter(available__gt=0)
    return books


def visible_loans(user) -> QuerySet[Loan]:
    """Staff see every loan, everybody else only their own."""
    loans = Loan.objects.select_related("book", "borrower")
    return loans if user.is_staff else loans.filter(borrower=user)


@transaction.atomic
def borrow_book(user, book_id, days: int = DEFAULT_LOAN_DAYS) -> Loan:
    """Lend one copy of a book to `user`.

    The book row is locked for the duration of the transaction: two people
    borrowing the last copy at the same moment cannot both succeed.
    """
    book = Book.objects.select_for_update().filter(pk=book_id).first()
    if book is None:
        raise LibraryError("book_not_found", "This book does not exist.")
    if Loan.objects.filter(book=book, borrower=user, returned_at__isnull=True).exists():
        raise LibraryError("already_borrowed", "You already have a copy of this book.")
    if book.loans.filter(returned_at__isnull=True).count() >= book.copies:
        raise LibraryError("no_copy_left", "No copy of this book is available right now.")
    now = timezone.now()
    return Loan.objects.create(book=book, borrower=user, borrowed_at=now, due_at=now + timedelta(days=days))


@transaction.atomic
def return_loan(user, loan_id) -> Loan:
    """Mark a loan as returned. Only the borrower (or staff) may do it."""
    loan = visible_loans(user).select_for_update(of=("self",)).filter(pk=loan_id).first()
    if loan is None:
        raise LibraryError("loan_not_found", "This loan does not exist.")
    if loan.returned_at is not None:
        raise LibraryError("already_returned", "This book was already returned.")
    loan.returned_at = timezone.now()
    loan.save(update_fields=["returned_at", "updated_at"])
    return loan
