from __future__ import annotations

from typing import Iterable, Optional

from django.db.models import Count, Prefetch, Q
from django.utils import timezone

from .models.domain import (
    Book,
    BookCopy,
    Reader,
    Loan,
    Reservation,
    FineTransaction,
)


# ======================================================
# Libros
# ======================================================
def book_detail(book_id: int) -> Book | None:
    return (
        Book.objects.select_related("publisher")
        .prefetch_related("authors", "categories", Prefetch("copies", queryset=BookCopy.objects.order_by("barcode")))
        .filter(pk=book_id)
        .first()
    )


def search_books(*, q: str = "", author_id: Optional[int] = None, tag_slug: Optional[str] = None, available_only: bool = False):
    qs = Book.objects.select_related("publisher").prefetch_related("authors", "categories")
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(subtitle__icontains=q) | Q(isbn13__icontains=q))
    if author_id:
        qs = qs.filter(authors__id=author_id)
    if tag_slug:
        qs = qs.filter(categories__slug=tag_slug)
    if available_only:
        qs = qs.filter(copies_available_cache__gt=0)
    return qs.distinct().order_by("title")


def copies_available_for_book(book_id: int):
    return BookCopy.objects.filter(book_id=book_id, status="AVAILABLE").order_by("barcode")


def copy_by_barcode(barcode: str) -> BookCopy | None:
    return BookCopy.objects.select_related("book").filter(barcode=barcode).first()


# ======================================================
# Lectores
# ======================================================
def reader_detail(reader_id: int) -> Reader | None:
    return Reader.objects.select_related("policy", "user").filter(pk=reader_id).first()


def reader_active_loans(reader_id: int):
    return (
        Loan.objects.select_related("book", "copy", "reader")
        .filter(reader_id=reader_id, status__in=("ACTIVE", "OVERDUE"))
        .order_by("due_date", "-created_at")
    )


def reader_reservations(reader_id: int):
    return (
        Reservation.objects.select_related("book", "reader")
        .filter(reader_id=reader_id, status="PENDING")
        .order_by("queue_position", "-placed_at")
    )


def reader_fine_ledger(reader_id: int):
    return FineTransaction.objects.select_related("reader", "loan").filter(reader_id=reader_id).order_by("-recorded_at")


# ======================================================
# Dashboards simples
# ======================================================
def popular_books(limit: int = 10):
    return (
        Book.objects.annotate(times=Count("loans"))
        .order_by("-times", "title")
        .values("id", "title", "times")[:limit]
    )


def overdue_loans_summary():
    today = timezone.localdate()
    return (
        Loan.objects.filter(status__in=("ACTIVE", "OVERDUE"), due_date__lt=today)
        .select_related("book", "reader", "copy")
        .order_by("due_date")
    )


def queue_length_per_book(book_ids: Iterable[int] | None = None):
    qs = Reservation.objects.filter(status="PENDING").values("book_id").annotate(queue=Count("id")).order_by("-queue")
    if book_ids:
        qs = qs.filter(book_id__in=list(book_ids))
    return qs
