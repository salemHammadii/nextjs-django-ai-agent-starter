from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import TimeStampedModel


class Book(TimeStampedModel):
    """A title the library owns, in one or several copies."""

    title = models.CharField(max_length=255)
    author = models.CharField(max_length=255)
    isbn = models.CharField(max_length=20, blank=True)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    copies = models.PositiveSmallIntegerField(default=1)
    # The book's file (a PDF, say). Attached through a provisional upload, see
    # `services.create_book`. SET_NULL: losing the file must never delete the book.
    document = models.ForeignKey("documents.Document", null=True, blank=True, on_delete=models.SET_NULL, related_name="books")

    class Meta:
        ordering = ["title"]

    def __str__(self) -> str:
        return f"{self.title} ({self.author})"


class Loan(TimeStampedModel):
    """One copy of a book lent to a user. `returned_at` is NULL while it is out."""

    book = models.ForeignKey(Book, on_delete=models.PROTECT, related_name="loans")
    borrower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="loans")
    borrowed_at = models.DateTimeField(default=timezone.now)
    due_at = models.DateTimeField()
    returned_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-borrowed_at"]
        constraints = [
            # A user cannot hold the same title twice at the same time.
            models.UniqueConstraint(
                fields=["book", "borrower"], condition=Q(returned_at__isnull=True), name="one_active_loan_per_user_and_book"
            ),
        ]

    @property
    def is_active(self) -> bool:
        return self.returned_at is None

    @property
    def is_overdue(self) -> bool:
        return self.is_active and self.due_at < timezone.now()

    def __str__(self) -> str:
        return f"{self.book.title} -> {self.borrower}"
