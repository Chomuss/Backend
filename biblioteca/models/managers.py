from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import models
from django.utils import timezone


# ======================================================
# Book
# ======================================================
class BookQS(models.QuerySet):
    def with_available(self) -> "BookQS":
        return self.filter(copies_available_cache__gt=0)

    def by_author(self, author_id: int) -> "BookQS":
        return self.filter(authors__id=author_id)

    def by_category_slug(self, slug: str) -> "BookQS":
        return self.filter(categories__slug=slug)

    def search(self, q: str) -> "BookQS":
        v = (q or "").strip()
        if not v:
            return self
        return self.filter(models.Q(title__icontains=v) | models.Q(subtitle__icontains=v) | models.Q(isbn13__icontains=v))


class BookManager(models.Manager):
    def get_queryset(self) -> BookQS: 
        return BookQS(self.model, using=self._db)

    # proxies
    def with_available(self) -> BookQS:
        return self.get_queryset().with_available()

    def search(self, q: str) -> BookQS:
        return self.get_queryset().search(q)


# ======================================================
# BookCopy
# ======================================================
class BookCopyQS(models.QuerySet):
    def available(self) -> "BookCopyQS":
        return self.filter(status="AVAILABLE")

    def in_circulation(self) -> "BookCopyQS":
        return self.exclude(status__in=("LOST", "DAMAGED", "MAINTENANCE"))

    def at_location(self, location: str) -> "BookCopyQS":
        return self.filter(location=location)


class BookCopyManager(models.Manager):
    def get_queryset(self) -> BookCopyQS:
        return BookCopyQS(self.model, using=self._db)

    def available(self) -> BookCopyQS:
        return self.get_queryset().available()


# ======================================================
# Reader
# ======================================================
class ReaderQS(models.QuerySet):
    def active(self) -> "ReaderQS":
        return self.filter(status="ACTIVE")

    def suspended(self) -> "ReaderQS":
        return self.filter(status="SUSPENDED")

    def owing(self) -> "ReaderQS":
        return self.filter(fines_balance__gt=Decimal("0.00"))


class ReaderManager(models.Manager):
    def get_queryset(self) -> ReaderQS: 
        return ReaderQS(self.model, using=self._db)

    def active(self) -> ReaderQS:
        return self.get_queryset().active()

    def owing(self) -> ReaderQS:
        return self.get_queryset().owing()


# ======================================================
# Loan
# ======================================================
class LoanQS(models.QuerySet):
    def active(self) -> "LoanQS":
        return self.filter(status__in=("ACTIVE", "OVERDUE"))

    def returned(self) -> "LoanQS":
        return self.filter(status="RETURNED")

    def overdue(self) -> "LoanQS":
        today = timezone.localdate()
        return self.filter(status__in=("ACTIVE", "OVERDUE"), due_date__lt=today)

    def for_reader(self, reader: Any) -> "LoanQS":
        rid = getattr(reader, "id", reader)
        return self.filter(reader_id=rid)

    def for_copy(self, copy: Any) -> "LoanQS":
        cid = getattr(copy, "id", copy)
        return self.filter(copy_id=cid)


class LoanManager(models.Manager):
    def get_queryset(self) -> LoanQS:
        return LoanQS(self.model, using=self._db)

    def active(self) -> LoanQS:
        return self.get_queryset().active()

    def overdue(self) -> LoanQS:
        return self.get_queryset().overdue()


# ======================================================
# Reservation
# ======================================================
class ReservationQS(models.QuerySet):
    def pending(self) -> "ReservationQS":
        return self.filter(status="PENDING")

    def active(self) -> "ReservationQS":
        return self.filter(status__in=("PENDING",))

    def for_book(self, book: Any) -> "ReservationQS":
        bid = getattr(book, "id", book)
        return self.filter(book_id=bid).order_by("queue_position", "placed_at")

    def for_reader(self, reader: Any) -> "ReservationQS":
        rid = getattr(reader, "id", reader)
        return self.filter(reader_id=rid)


class ReservationManager(models.Manager):
    def get_queryset(self) -> ReservationQS: 
        return ReservationQS(self.model, using=self._db)

    def pending(self) -> ReservationQS:
        return self.get_queryset().pending()

    def for_book(self, book: Any) -> ReservationQS:
        return self.get_queryset().for_book(book)


# ======================================================
# Fine transactions
# ======================================================
class FineTxQS(models.QuerySet):
    def debits(self) -> "FineTxQS":
        return self.filter(direction="DEBIT")

    def credits(self) -> "FineTxQS":
        return self.filter(direction="CREDIT")

    def for_reader(self, reader: Any) -> "FineTxQS":
        rid = getattr(reader, "id", reader)
        return self.filter(reader_id=rid)


class FineTxManager(models.Manager):
    def get_queryset(self) -> FineTxQS:
        return FineTxQS(self.model, using=self._db)

    def debits(self) -> FineTxQS:
        return self.get_queryset().debits()

    def credits(self) -> FineTxQS:
        return self.get_queryset().credits()
