"""Library rules (services) and API (who can do what)."""
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.library import services
from apps.library.models import Book, Loan

pytestmark = pytest.mark.django_db
BOOKS, LOANS = "/api/v1/library/books", "/api/v1/library/loans"


@pytest.fixture
def make_user(db):
    def _make(username, **extra):
        return get_user_model().objects.create_user(username=username, email=f"{username}@example.com", password="x", **extra)

    return _make


@pytest.fixture
def admin(make_user):
    return make_user("admin")


@pytest.fixture
def bob(make_user):
    return make_user("bob")


@pytest.fixture
def librarian(make_user):
    return make_user("lib", is_staff=True)


@pytest.fixture
def book(db):
    return Book.objects.create(title="Fluent Python", author="Luciano Ramalho", year=2022, copies=1)


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


class TestRules:
    def test_borrowing_takes_a_copy_and_sets_the_due_date(self, admin, book):
        loan = services.borrow_book(admin, book.pk, days=7)
        assert loan.is_active and not loan.is_overdue
        assert abs((loan.due_at - loan.borrowed_at) - timedelta(days=7)) < timedelta(seconds=1)
        assert services.books_with_availability().get(pk=book.pk).available == 0

    def test_the_last_copy_cannot_be_borrowed_twice(self, admin, bob, book):
        services.borrow_book(admin, book.pk)
        with pytest.raises(services.LibraryError) as error:
            services.borrow_book(bob, book.pk)
        assert error.value.code == "no_copy_left"

    def test_a_user_cannot_hold_two_copies_of_a_title(self, admin):
        book = Book.objects.create(title="Two copies", author="x", copies=2)
        services.borrow_book(admin, book.pk)
        with pytest.raises(services.LibraryError) as error:
            services.borrow_book(admin, book.pk)
        assert error.value.code == "already_borrowed"

    def test_returning_frees_the_copy_and_is_not_repeatable(self, admin, bob, book):
        loan = services.borrow_book(admin, book.pk)
        services.return_loan(admin, loan.pk)
        assert services.books_with_availability().get(pk=book.pk).available == 1
        with pytest.raises(services.LibraryError) as error:
            services.return_loan(admin, loan.pk)
        assert error.value.code == "already_returned"
        services.borrow_book(bob, book.pk)  # the freed copy can be lent again

    def test_one_cannot_return_someone_elses_loan(self, admin, bob, book):
        loan = services.borrow_book(admin, book.pk)
        with pytest.raises(services.LibraryError) as error:
            services.return_loan(bob, loan.pk)
        assert error.value.code == "loan_not_found"  # not "forbidden": it does not exist for bob

    def test_unknown_book(self, admin):
        with pytest.raises(services.LibraryError) as error:
            services.borrow_book(admin, "00000000-0000-0000-0000-000000000000")
        assert error.value.code == "book_not_found"

    def test_overdue_loans_are_flagged(self, admin, book):
        loan = Loan.objects.create(book=book, borrower=admin, due_at=timezone.now() - timedelta(days=1))
        assert loan.is_overdue

    def test_search_by_title_author_and_availability(self, admin, book):
        Book.objects.create(title="Refactoring", author="Martin Fowler", copies=1)
        assert [b.title for b in services.search_books("fowler")] == ["Refactoring"]
        services.borrow_book(admin, book.pk)
        assert [b.title for b in services.search_books(only_available=True)] == ["Refactoring"]


class TestApi:
    def test_requires_authentication(self):
        assert APIClient().get(BOOKS).status_code in (401, 403)

    def test_everybody_reads_the_catalogue_with_availability(self, admin, book):
        body = client_for(admin).get(BOOKS).json()
        assert body["results"][0]["title"] == "Fluent Python" and body["results"][0]["available"] == 1

    def test_only_staff_change_the_catalogue(self, admin, librarian):
        payload = {"title": "New", "author": "A", "copies": 2}
        assert client_for(admin).post(BOOKS, payload, format="json").status_code == 403
        created = client_for(librarian).post(BOOKS, payload, format="json")
        assert created.status_code == 201 and created.json()["available"] == 2
        assert client_for(admin).delete(f"{BOOKS}/{created.json()['id']}").status_code == 403

    def test_borrow_then_conflict_then_return(self, admin, bob, book):
        borrowed = client_for(admin).post(f"{BOOKS}/{book.pk}/borrow")
        assert borrowed.status_code == 201
        refused = client_for(bob).post(f"{BOOKS}/{book.pk}/borrow")
        assert refused.status_code == 409 and refused.json()["code"] == "no_copy_left"
        returned = client_for(admin).post(f"{LOANS}/{borrowed.json()['id']}/return")
        assert returned.status_code == 200 and returned.json()["returned_at"]

    def test_loans_are_private_but_staff_see_all(self, admin, bob, librarian, book):
        services.borrow_book(admin, book.pk)
        assert client_for(admin).get(LOANS).json()["count"] == 1
        assert client_for(bob).get(LOANS).json()["count"] == 0
        assert client_for(librarian).get(LOANS).json()["count"] == 1

    def test_returning_someone_elses_loan_is_a_404(self, admin, bob, book):
        loan = services.borrow_book(admin, book.pk)
        assert client_for(bob).post(f"{LOANS}/{loan.pk}/return").status_code == 404

    def test_search_filters(self, admin, book):
        Book.objects.create(title="Refactoring", author="Fowler", copies=1)
        assert client_for(admin).get(BOOKS, {"q": "fowler"}).json()["count"] == 1
        services.borrow_book(admin, book.pk)
        assert client_for(admin).get(BOOKS, {"available": "1"}).json()["count"] == 1
        assert client_for(admin).get(LOANS, {"active": "1"}).json()["count"] == 1


def test_seed_is_idempotent(admin):
    call_command("seed_demo_library")
    call_command("seed_demo_library")
    assert Book.objects.count() == 10
    assert Loan.objects.filter(borrower=admin, returned_at__isnull=True).count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_people_racing_for_the_last_copy_cannot_both_win(admin, bob, book):
    """Needs a real database lock: skipped on SQLite, meaningful on PostgreSQL (the compose database)."""
    from concurrent.futures import ThreadPoolExecutor

    from django.db import connection, connections

    if connection.vendor != "postgresql":
        pytest.skip("row locks need PostgreSQL")

    def attempt(user):
        try:
            services.borrow_book(user, book.pk)
            return "ok"
        except services.LibraryError as exc:
            return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = sorted(pool.map(attempt, [admin, bob]))
    assert results == ["no_copy_left", "ok"]
