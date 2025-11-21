from __future__ import annotations

import csv
from io import StringIO

from django.db import transaction
from django.http import HttpResponse
from django.utils.timezone import now
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models.domain import (
    Author,
    Publisher,
    CategoryTag,
    Book,
    BookCopy,
    Reader,
    Loan,
    Reservation,
    Fine,
)
from ..services import commands as cmd
from .serializers import (
    # Catálogos
    AuthorReadSerializer, AuthorWriteSerializer,
    PublisherReadSerializer, PublisherWriteSerializer,
    CategoryTagReadSerializer, CategoryTagWriteSerializer,
    # Libros / Copias
    BookReadSerializer, BookWriteSerializer,
    BookCopyReadSerializer, BookCopyWriteSerializer,
    # Lectores
    ReaderReadSerializer, ReaderWriteSerializer,
    # Préstamos
    LoanReadSerializer, LoanCreateSerializer, LoanReturnSerializer, LoanRenewSerializer,
    # Reservas
    ReservationReadSerializer, ReservationCreateSerializer, ReservationCancelSerializer,
    # Multas
    FineReadSerializer, FinePaymentSerializer,
)

from .filters import (
    AuthorFilter, PublisherFilter, CategoryTagFilter,
    BookFilter, BookCopyFilter, ReaderFilter,
    LoanFilter, ReservationFilter, FineFilter,
)
from .permissions import (
    IsLibrarianOrReadOnly,
    IsStaffOrSelf,
    LoanObjectPermission,
)
from .throttles import ExportThrottle


# ==============================
# Base con serializer por acción
# ==============================
class SmartModelViewSet(viewsets.ModelViewSet):
    serializer_action_classes: dict[str, type] = {}
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())


# ==============================
# Catálogos: autores, editoriales, tags
# ==============================
class AuthorViewSet(SmartModelViewSet):
    queryset = Author.objects.all().order_by("full_name", "id")
    permission_classes = [IsAuthenticated, IsLibrarianOrReadOnly]
    serializer_class = AuthorReadSerializer
    serializer_action_classes = {"create": AuthorWriteSerializer, "update": AuthorWriteSerializer, "partial_update": AuthorWriteSerializer}
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = AuthorFilter
    search_fields = ("full_name", "slug", "country")
    ordering_fields = ("full_name", "birth_year", "death_year", "created_at", "updated_at", "id")
    ordering = ("full_name", "id")


class PublisherViewSet(SmartModelViewSet):
    queryset = Publisher.objects.all().order_by("name")
    permission_classes = [IsAuthenticated, IsLibrarianOrReadOnly]
    serializer_class = PublisherReadSerializer
    serializer_action_classes = {"create": PublisherWriteSerializer, "update": PublisherWriteSerializer, "partial_update": PublisherWriteSerializer}
    filterset_class = PublisherFilter
    search_fields = ("name",)
    ordering_fields = ("name", "created_at")


class CategoryTagViewSet(SmartModelViewSet):
    queryset = CategoryTag.objects.all().order_by("name")
    permission_classes = [IsAuthenticated, IsLibrarianOrReadOnly]
    serializer_class = CategoryTagReadSerializer
    serializer_action_classes = {"create": CategoryTagWriteSerializer, "update": CategoryTagWriteSerializer, "partial_update": CategoryTagWriteSerializer}
    filterset_class = CategoryTagFilter
    search_fields = ("name", "slug")
    ordering_fields = ("name", "created_at")


# ==============================
# Libros y Copias
# ==============================
class BookViewSet(SmartModelViewSet):
    queryset = (
        Book.objects.select_related("publisher")
        .prefetch_related("authors", "categories")
        .all()
    )
    permission_classes = [IsAuthenticated, IsLibrarianOrReadOnly]
    serializer_class = BookReadSerializer
    serializer_action_classes = {"create": BookWriteSerializer, "update": BookWriteSerializer, "partial_update": BookWriteSerializer}
    filterset_class = BookFilter
    search_fields = ("isbn13", "title", "subtitle", "authors__display_name", "categories__name", "publisher__name")
    ordering_fields = ("title", "published_year", "created_at", "copies_total_cache", "copies_available_cache")
    ordering = ("title",)

    @action(detail=True, methods=["post"], url_path="refresh-caches")
    def refresh_caches(self, request, pk=None):
        """Recalcula caches de copias para el libro."""
        book = self.get_object()
        res = cmd.refresh_book_caches(book_id=book.id)
        ok = res.ok
        return Response({"ok": ok, "detail": res.detail}, status=status.HTTP_200_OK if ok else status.HTTP_400_BAD_REQUEST)

    @action(
        detail=False,
        methods=["get"],
        url_path="export",
        throttle_classes=[ExportThrottle],
    )
    def export(self, request):
        """Exporta listado de libros (CSV simple)."""
        qs = self.filter_queryset(self.get_queryset())
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["isbn13", "title", "subtitle", "publisher", "published_year", "authors", "categories", "available/total"])
        for b in qs:
            authors = "; ".join(b.authors.values_list("display_name", flat=True))
            cats = "; ".join(b.categories.values_list("name", flat=True))
            w.writerow([b.isbn13, b.title, b.subtitle or "", getattr(b.publisher, "name", "") or "", b.published_year or "", authors, cats, f"{b.copies_available_cache}/{b.copies_total_cache}"])
        data = "\ufeff" + buf.getvalue()
        resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="biblioteca_libros_{now():%Y%m%d}.csv"'
        return resp


class BookCopyViewSet(SmartModelViewSet):
    queryset = BookCopy.objects.select_related("book").all()
    permission_classes = [IsAuthenticated, IsLibrarianOrReadOnly]
    serializer_class = BookCopyReadSerializer
    serializer_action_classes = {"create": BookCopyWriteSerializer, "update": BookCopyWriteSerializer, "partial_update": BookCopyWriteSerializer}
    filterset_class = BookCopyFilter
    search_fields = ("barcode", "book__title", "book__isbn13")
    ordering_fields = ("created_at", "status", "book__title")
    ordering = ("-created_at",)


# ==============================
# Lectores
# ==============================
class ReaderViewSet(SmartModelViewSet):
    queryset = Reader.objects.all()
    permission_classes = [IsAuthenticated, IsStaffOrSelf]
    serializer_class = ReaderReadSerializer
    serializer_action_classes = {"create": ReaderWriteSerializer, "update": ReaderWriteSerializer, "partial_update": ReaderWriteSerializer}
    filterset_class = ReaderFilter
    search_fields = ("full_name", "email", "code", "document_id")
    ordering_fields = ("full_name", "created_at")
    ordering = ("full_name",)


# ==============================
# Préstamos
# ==============================
class LoanViewSet(SmartModelViewSet):
    queryset = Loan.objects.select_related("book", "copy", "reader").all()
    permission_classes = [IsAuthenticated, LoanObjectPermission]
    serializer_class = LoanReadSerializer
    filterset_class = LoanFilter
    search_fields = ("book__title", "book__isbn13", "reader__full_name", "copy__barcode")
    ordering_fields = ("start_date", "due_date", "returned_at", "status", "fine_accrued")
    ordering = ("-start_date",)

    serializer_action_classes = {
        "create": LoanCreateSerializer,
    }

    def perform_create(self, serializer):
        self.instance = serializer.save()

    @action(detail=True, methods=["post"], url_path="return")
    def mark_returned(self, request, pk=None):
        lo = self.get_object()
        s = LoanReturnSerializer(data=request.data, context={"loan": lo, "request": request})
        s.is_valid(raise_exception=True)
        obj = s.save()
        return Response(LoanReadSerializer(obj).data)

    @action(detail=True, methods=["post"], url_path="renew")
    def renew(self, request, pk=None):
        lo = self.get_object()
        s = LoanRenewSerializer(data=request.data, context={"loan": lo, "request": request})
        s.is_valid(raise_exception=True)
        obj = s.save()
        return Response(LoanReadSerializer(obj).data)


# ==============================
# Reservas
# ==============================
class ReservationViewSet(SmartModelViewSet):
    queryset = Reservation.objects.select_related("book", "reader").all()
    permission_classes = [IsAuthenticated, LoanObjectPermission]
    serializer_class = ReservationReadSerializer
    serializer_action_classes = {"create": ReservationCreateSerializer}
    filterset_class = ReservationFilter
    search_fields = ("book__title", "reader__full_name")
    ordering_fields = ("created_at", "status", "expires_at")
    ordering = ("-created_at",)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        rv = self.get_object()
        s = ReservationCancelSerializer(data=request.data, context={"reservation": rv, "request": request})
        s.is_valid(raise_exception=True)
        obj = s.save()
        return Response(ReservationReadSerializer(obj).data)


# ==============================
# Multas
# ==============================
class FineViewSet(SmartModelViewSet):
    queryset = Fine.objects.select_related("loan", "reader").all()
    permission_classes = [IsAuthenticated, IsLibrarianOrReadOnly]
    serializer_class = FineReadSerializer
    filterset_class = FineFilter
    search_fields = ("reader__full_name", "loan__book__title")
    ordering_fields = ("created_at", "amount", "paid_at")
    ordering = ("-created_at",)

    @action(detail=True, methods=["post"], url_path="pay")
    @transaction.atomic
    def pay(self, request, pk=None):
        fine = self.get_object()
        s = FinePaymentSerializer(data=request.data, context={"fine": fine, "request": request})
        s.is_valid(raise_exception=True)
        obj = s.save()
        return Response(FineReadSerializer(obj).data)
