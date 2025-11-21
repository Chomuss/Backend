from __future__ import annotations

import csv
import io
import logging
from pathlib import Path
from typing import Optional

from django.conf import settings
from django.utils import timezone

try:
    from celery import shared_task
except Exception: 
    def shared_task(*d, **k):
        def deco(fn): return fn
        return deco

from ..models.domain import Book, Loan, Reservation, Reader, FineTransaction

logger = logging.getLogger(__name__)


def _export_dir() -> Path:
    base = getattr(settings, "BIBLIO_EXPORT_DIR", None)
    if not base:
        base = getattr(settings, "MEDIA_ROOT", "/tmp")
    p = Path(base) / "biblioteca_exports"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _write_csv(headers, rows, file_path: Path) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for r in rows:
        w.writerow(r)
    data = "\ufeff" + buf.getvalue()
    file_path.write_text(data, encoding="utf-8")
    return str(file_path)


@shared_task
def export_inventory_csv() -> str:
    """
    Exporta catálogo de libros y copias.
    """
    now = timezone.localtime()
    path = _export_dir() / f"inventory_{now:%Y%m%d_%H%M}.csv"
    headers = [
        "book_id", "isbn13", "title", "publisher", "published_year",
        "copies_total", "copies_available",
    ]
    rows = []
    for b in Book.objects.select_related("publisher").order_by("title"):
        rows.append([
            b.id, b.isbn13, b.title,
            getattr(b.publisher, "name", "") if b.publisher_id else "",
            b.published_year or "",
            b.copies_total_cache, b.copies_available_cache,
        ])
    return _write_csv(headers, rows, path)


@shared_task
def export_loans_csv(date_from: Optional[str] = None, date_to: Optional[str] = None) -> str:
    """
    Exporta préstamos (rango opcional por created_at: 'YYYY-MM-DD').
    """
    now = timezone.localtime()
    path = _export_dir() / f"loans_{now:%Y%m%d_%H%M}.csv"
    headers = [
        "loan_id", "status", "book", "barcode", "reader", "created_at", "due_date", "returned_at", "fine_accrued",
    ]
    qs = Loan.objects.select_related("book", "copy", "reader").order_by("-created_at")
    if date_from:
        qs = qs.filter(created_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(created_at__date__lte=date_to)
    rows = []
    for lo in qs:
        rows.append([
            lo.id, lo.status, lo.book.title,
            lo.copy.barcode if lo.copy_id else "",
            lo.reader.full_name,
            timezone.localtime(lo.created_at).isoformat(),
            lo.due_date.isoformat() if lo.due_date else "",
            timezone.localtime(lo.returned_at).isoformat() if lo.returned_at else "",
            str(lo.fine_accrued or "0"),
        ])
    return _write_csv(headers, rows, path)


@shared_task
def export_reservations_csv() -> str:
    """
    Exporta reservas.
    """
    now = timezone.localtime()
    path = _export_dir() / f"reservations_{now:%Y%m%d_%H%M}.csv"
    headers = ["reservation_id", "status", "book", "reader", "placed_at", "expires_at", "fulfilled_loan"]
    rows = []
    for r in Reservation.objects.select_related("book", "reader").order_by("-placed_at"):
        rows.append([
            r.id, r.status, r.book.title, r.reader.full_name,
            timezone.localtime(r.placed_at).isoformat(),
            timezone.localtime(r.expires_at).isoformat() if r.expires_at else "",
            r.fulfilled_by_loan_id or "",
        ])
    return _write_csv(headers, rows, path)


@shared_task
def export_readers_debt_csv(min_balance: int | float = 0) -> str:
    """
    Exporta lectores con saldo de multas > min_balance.
    """
    now = timezone.localtime()
    path = _export_dir() / f"readers_debt_{now:%Y%m%d_%H%M}.csv"
    headers = ["reader_id", "full_name", "email", "phone", "balance"]
    qs = Reader.objects.filter(fines_balance__gt=min_balance).order_by("-fines_balance")
    rows = [[r.id, r.full_name, r.email or "", r.phone or "", str(r.fines_balance)] for r in qs]
    return _write_csv(headers, rows, path)


@shared_task
def export_fines_csv() -> str:
    """
    Exporta movimientos de multas.
    """
    now = timezone.localtime()
    path = _export_dir() / f"fines_{now:%Y%m%d_%H%M}.csv"
    headers = ["txn_id", "reader", "loan_id", "amount", "direction", "reason", "recorded_at"]
    rows = []
    for t in FineTransaction.objects.select_related("reader").order_by("-recorded_at"):
        rows.append([
            t.id, t.reader.full_name, t.loan_id or "", str(t.amount), t.direction, t.reason or "",
            timezone.localtime(t.recorded_at).isoformat(),
        ])
    return _write_csv(headers, rows, path)
