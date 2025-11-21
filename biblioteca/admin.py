from __future__ import annotations

import csv
from io import StringIO

from django.contrib import admin
from django.http import HttpResponse


from .models.domain import (
    Author, Publisher, CategoryTag,
    Book, BookCopy, Reader,
    Loan, Reservation, Fine,
)


# =============== Catálogos ===============
@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    list_display = ("id", "full_name", "created_at")
    search_fields = ("full_name", "slug", "country")
    ordering = ("full_name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Publisher)
class PublisherAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "created_at")
    search_fields = ("name",)
    ordering = ("name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(CategoryTag)
class CategoryTagAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "slug", "created_at")
    search_fields = ("name", "slug")
    ordering = ("name",)
    readonly_fields = ("created_at", "updated_at")


# =============== Inlines ===============
class BookCopyInline(admin.TabularInline):
    model = BookCopy
    extra = 0
    fields = ("barcode", "status", "created_at")
    readonly_fields = ("created_at",)


# =============== Libros / Copias ===============
@admin.action(description="Exportar libros (CSV)")
def action_export_books(modeladmin, request, queryset):
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(["isbn13", "title", "publisher", "year"])
    for b in queryset.select_related("publisher"):
        w.writerow([
            b.isbn13, b.title,
            getattr(b.publisher, "name", "") or "",
            b.published_year or ""
        ])
    resp = HttpResponse("\ufeff" + buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = "attachment; filename=biblioteca_libros.csv"
    return resp


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("id", "isbn13", "title", "publisher", "published_year", "created_at")
    list_filter = ("publisher", "published_year")
    search_fields = ("isbn13", "title")
    ordering = ("title",)
    readonly_fields = ("created_at", "updated_at")
    inlines = [BookCopyInline]
    actions = [action_export_books]


@admin.register(BookCopy)
class BookCopyAdmin(admin.ModelAdmin):
    list_display = ("id", "barcode", "book", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("barcode", "book__title", "book__isbn13")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")


# =============== Lectores ===============
@admin.register(Reader)
class ReaderAdmin(admin.ModelAdmin):
    list_display = ("id", "full_name", "email", "phone", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("full_name", "email")
    ordering = ("full_name",)
    readonly_fields = ("created_at", "updated_at")


# =============== Préstamos / Reservas / Multas ===============
@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ("id", "book", "copy", "reader", "status", "start_date", "due_date", "created_at")
    list_filter = ("status", "start_date", "due_date", "created_at")
    search_fields = ("book__title", "copy__barcode", "reader__full_name")
    ordering = ("-start_date",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("id", "book", "reader", "status", "expires_at", "created_at")
    list_filter = ("status", "expires_at", "created_at")
    search_fields = ("book__title", "reader__full_name")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Fine)
class FineAdmin(admin.ModelAdmin):
    list_display = ("id", "reader", "loan", "amount", "paid_at", "created_at")
    list_filter = ("paid_at", "created_at")
    search_fields = ("reader__full_name", "loan__book__title")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")
