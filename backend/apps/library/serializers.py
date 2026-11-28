from rest_framework import serializers

from apps.library.models import Book, Loan


class BookSerializer(serializers.ModelSerializer):
    # Annotated by `services.books_with_availability()`.
    available = serializers.IntegerField(read_only=True)

    class Meta:
        model = Book
        fields = ("id", "title", "author", "isbn", "year", "copies", "available")
        read_only_fields = ("id", "available")


class LoanSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source="book.title", read_only=True)
    book_author = serializers.CharField(source="book.author", read_only=True)
    borrower = serializers.CharField(source="borrower.username", read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Loan
        fields = ("id", "book", "book_title", "book_author", "borrower", "borrowed_at", "due_at", "returned_at", "is_overdue")
        read_only_fields = fields
