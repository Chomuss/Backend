from __future__ import annotations

import csv
import io
import logging
from datetime import datetime
from typing import Optional

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone

from ..models.domain import Booking

logger = logging.getLogger(__name__)

from celery import shared_task


def _parse_dt(dt: datetime | str | None) -> Optional[datetime]:
    if not dt:
        return None
    if isinstance(dt, datetime):
        return timezone.make_aware(dt) if timezone.is_naive(dt) else dt
    try:
        parsed = datetime.fromisoformat(dt.replace("Z", "+00:00"))
        return timezone.make_aware(parsed) if timezone.is_naive(parsed) else parsed
    except Exception:
        return None


def _serialize_booking_row(b: Booking) -> list[str]:
    return [
        str(b.id),
        getattr(b.space, "code", "") if b.space_id else "",
        b.title or "",
        b.status or "",
        b.start_at.isoformat() if b.start_at else "",
        b.end_at.isoformat() if b.end_at else "",
        str(b.occupant_count or 0),
        getattr(getattr(b, "layout", None), "code", "") if b.layout_id else "",
        b.purpose or "",
        getattr(getattr(b, "created_by", None), "username", "") if b.created_by_id else "",
        b.created_at.isoformat() if b.created_at else "",
        b.updated_at.isoformat() if b.updated_at else "",
    ]


@shared_task(name="sala.export.bookings_csv")
def export_bookings_csv(
    *,
    date_from: datetime | str,
    date_to: datetime | str,
    space_id: Optional[int] = None,
    to_path: Optional[str] = None,
) -> dict:
    """
    Exporta reservas a CSV (rango por start_at). Si 'to_path' se entrega, escribe en storage por defecto.
    Retorna metadata y, si no se escribe en storage, retorna el CSV en 'content' (bytes).
    """
    dt_from = _parse_dt(date_from)
    dt_to = _parse_dt(date_to)
    if not dt_from or not dt_to:
        return {"ok": False, "detail": "Parámetros de fecha inválidos."}

    qs = (
        Booking.objects.select_related("space", "layout", "created_by")
        .filter(start_at__gte=dt_from, start_at__lte=dt_to, is_deleted=False)
        .order_by("start_at", "id")
    )
    if space_id:
        qs = qs.filter(space_id=space_id)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "id", "space", "title", "status", "start_at", "end_at",
        "occupant_count", "layout", "purpose", "created_by", "created_at", "updated_at",
    ])
    for b in qs:
        writer.writerow(_serialize_booking_row(b))

    csv_str = buf.getvalue()
    buf.close()

    if to_path:
        if not to_path.lower().endswith(".csv"):
            to_path = f"{to_path.rstrip('/')}/bookings.csv"
        cf = ContentFile(csv_str.encode("utf-8"))
        saved = default_storage.save(to_path, cf)
        logger.info("[SALA][EXPORT] CSV guardado en storage: %s", saved)
        return {"ok": True, "path": saved, "count": qs.count()}

    return {"ok": True, "filename": "bookings.csv", "content": csv_str.encode("utf-8"), "count": qs.count()}
