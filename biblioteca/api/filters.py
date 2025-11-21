from __future__ import annotations

import django_filters
from django.db.models import Q

from ..models.domain import (
    Author,
    Publisher,
    CategoryTag,
    Book,
    BookCopy,
    Reader,
    Loan,
    Reservation,
    CirculationPolicy,
    FineTransaction,
)

# ======================================================
# Catálogos simples
# ======================================================
class AuthorFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")

    class Meta:
        model = Author
        fields = ["q"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(full_name__icontains=v))


class PublisherFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")

    class Meta:
        model = Publisher
        fields = ["q"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(name__icontains=v))


class CategoryTagFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")

    class Meta:
        model = CategoryTag
        fields = ["q"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(name__icontains=v) | Q(slug__icontains=v))


# ======================================================
# Book
# ======================================================
class BookFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    author = django_filters.NumberFilter(field_name="authors__id")
    category = django_filters.NumberFilter(field_name="categories__id")
    tag = django_filters.CharFilter(field_name="categories__slug")
    available_only = django_filters.BooleanFilter(method="only_available")

    class Meta:
        model = Book
        fields = ["q", "author", "category", "tag", "available_only"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return (
            queryset.filter(
                Q(title__icontains=v)
                | Q(subtitle__icontains=v)
                | Q(isbn13__icontains=v)
                | Q(authors__full_name__icontains=v)
            )
            .distinct()
        )

    def only_available(self, queryset, name, value):
        if value:
            return queryset.filter(copies_available_cache__gt=0)
        return queryset


# ======================================================
# BookCopy
# ======================================================
class BookCopyFilter(django_filters.FilterSet):
    book = django_filters.NumberFilter(field_name="book_id")
    status = django_filters.CharFilter()
    q = django_filters.CharFilter(method="search")

    class Meta:
        model = BookCopy
        fields = ["book", "status", "q"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(barcode__icontains=v) | Q(location__icontains=v))


# ======================================================
# Reader
# ======================================================
class ReaderFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    status = django_filters.CharFilter()
    with_debt = django_filters.BooleanFilter(method="has_debt")

    class Meta:
        model = Reader
        fields = ["q", "status", "with_debt"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(
            Q(full_name__icontains=v)
            | Q(email__icontains=v)
            | Q(phone__icontains=v)
            | Q(user__username__icontains=v)
        )

    def has_debt(self, queryset, name, value):
        if value is True:
            return queryset.filter(fines_balance__gt=0)
        if value is False:
            return queryset.filter(fines_balance__lte=0)
        return queryset


# ======================================================
# Loan
# ======================================================
class LoanFilter(django_filters.FilterSet):
    status = django_filters.CharFilter()
    reader = django_filters.NumberFilter(field_name="reader_id")
    book = django_filters.NumberFilter(field_name="book_id")
    overdue = django_filters.BooleanFilter(method="is_overdue")

    class Meta:
        model = Loan
        fields = ["status", "reader", "book", "overdue"]

    def is_overdue(self, queryset, name, value):
        from django.utils import timezone

        if value is None:
            return queryset
        today = timezone.localdate()
        if value:
            return queryset.filter(status__in=("ACTIVE", "OVERDUE"), due_date__lt=today)
        return queryset.exclude(status__in=("ACTIVE", "OVERDUE"), due_date__lt=today)


# ======================================================
# Reservation
# ======================================================
class ReservationFilter(django_filters.FilterSet):
    status = django_filters.CharFilter()
    reader = django_filters.NumberFilter(field_name="reader_id")
    book = django_filters.NumberFilter(field_name="book_id")

    class Meta:
        model = Reservation
        fields = ["status", "reader", "book"]


# ======================================================
# Policy 
# ======================================================
class PolicyFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")

    class Meta:
        model = CirculationPolicy
        fields = ["q"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(name__icontains=v))


# ======================================================
# FineTransaction
# ======================================================
class FineTransactionFilter(django_filters.FilterSet):
    reader = django_filters.NumberFilter(field_name="reader_id")
    direction = django_filters.CharFilter()
    recorded_at = django_filters.DateFromToRangeFilter()

    class Meta:
        model = FineTransaction
        fields = ["reader", "direction", "recorded_at"]


# Alias con el nombre que importas
class FineFilter(FineTransactionFilter):
    """Alias para cumplir con el import esperado."""
    pass
