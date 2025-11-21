from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, List, Optional, Tuple

from django.db.models import QuerySet
from django.utils import timezone

from .models.domain import Space, Booking, SpaceClosure, OccupancyLog


@dataclass
class QueryResult:
    ok: bool
    data: Any = None
    detail: str = ""


def _ok(data=None) -> QueryResult:
    return QueryResult(True, data=data, detail="")


def _fail(msg: str) -> QueryResult:
    return QueryResult(False, data=None, detail=msg)


# --------------------------------
# Space
# --------------------------------
def get_space(space_id: int) -> Optional[Space]:
    return (
        Space.objects.filter(id=space_id, is_deleted=False)
        .prefetch_related("tags")
        .first()
    )


def space_detail(space_id: int) -> QueryResult:
    sp = (
        Space.objects.filter(id=space_id, is_deleted=False)
        .prefetch_related("tags", "equipment", "layouts")
        .first()
    )
    if not sp:
        return _fail("Espacio no encontrado.")
    return _ok(sp)


def list_spaces(*, q: str = "", kind: Optional[str] = None) -> QuerySet[Space]:
    qs = Space.objects.active().select_related().prefetch_related("tags")
    if q:
        qs = qs.filter(code__icontains=q) | qs.filter(name__icontains=q) | qs.filter(building__icontains=q)
    if kind:
        qs = qs.filter(kind=kind)
    return qs.order_by("code")


# --------------------------------
# Bookings
# --------------------------------
def list_bookings(
    *,
    space_id: Optional[int] = None,
    status: Optional[str] = None,
    dt_from: Optional[datetime] = None,
    dt_to: Optional[datetime] = None,
) -> QuerySet[Booking]:
    qs = Booking.objects.filter(is_deleted=False).select_related("space", "layout", "created_by")
    if space_id:
        qs = qs.filter(space_id=space_id)
    if status:
        qs = qs.filter(status=status)
    if dt_from:
        qs = qs.filter(end_at__gte=dt_from)
    if dt_to:
        qs = qs.filter(start_at__lte=dt_to)
    return qs.order_by("-start_at", "-id")


def list_conflicts(
    *, space_id: int, start_at: datetime, end_at: datetime, exclude_id: Optional[int] = None
) -> QuerySet[Booking]:
    qs = Booking.objects.filter(
        space_id=space_id,
        is_deleted=False,
        status__in=["REQUESTED", "CONFIRMED"],
        start_at__lt=end_at,
        end_at__gt=start_at,
    )
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    return qs.select_related("space", "layout", "created_by").order_by("start_at")


def next_bookings_for_space(*, space_id: int, limit: int = 5) -> List[Booking]:
    now = timezone.now()
    return list(
        Booking.objects.filter(space_id=space_id, is_deleted=False, end_at__gte=now)
        .order_by("start_at")[:limit]
    )


# --------------------------------
# Disponibilidad / Intervalos
# --------------------------------
def busy_intervals_for_space(*, space_id: int, start_at: datetime, end_at: datetime) -> List[Tuple[datetime, datetime, str]]:
    """
    Devuelve intervalos ocupados por reservas (REQUESTED/CONFIRMED) y cierres.
    Formato: (ini, fin, tipo) donde tipo = "BOOKING"|"CLOSURE".
    """
    items: List[Tuple[datetime, datetime, str]] = []

    for b in Booking.objects.filter(
        space_id=space_id,
        is_deleted=False,
        status__in=["REQUESTED", "CONFIRMED"],
        start_at__lt=end_at,
        end_at__gt=start_at,
    ).only("start_at", "end_at"):
        items.append((max(b.start_at, start_at), min(b.end_at, end_at), "BOOKING"))

    for c in SpaceClosure.objects.filter(
        space_id=space_id,
        is_deleted=False,
        starts_at__lt=end_at,
        ends_at__gt=start_at,
    ).only("starts_at", "ends_at"):
        items.append((max(c.starts_at, start_at), min(c.ends_at, end_at), "CLOSURE"))

    items.sort(key=lambda x: x[0])
    merged: List[Tuple[datetime, datetime, str]] = []
    for s, e, t in items:
        if not merged:
            merged.append((s, e, t))
            continue
        ps, pe, pt = merged[-1]
        if s <= pe:
            merged[-1] = (ps, max(pe, e), pt if pt == "CLOSURE" else t) 
        else:
            merged.append((s, e, t))
    return merged


def free_intervals_for_space(
    *, space_id: int, start_at: datetime, end_at: datetime, min_minutes: int = 15
) -> List[Tuple[datetime, datetime]]:
    busy = busy_intervals_for_space(space_id=space_id, start_at=start_at, end_at=end_at)
    free: List[Tuple[datetime, datetime]] = []
    cursor = start_at
    for s, e, _ in busy:
        if cursor < s:
            if (s - cursor).total_seconds() >= min_minutes * 60:
                free.append((cursor, s))
        cursor = max(cursor, e)
    if cursor < end_at and (end_at - cursor).total_seconds() >= min_minutes * 60:
        free.append((cursor, end_at))
    return free


# --------------------------------
# Ocupación / Métricas
# --------------------------------
def occupancy_summary(*, space_id: int, start_at: datetime, end_at: datetime) -> QueryResult:
    sp = Space.objects.filter(id=space_id, is_deleted=False).first()
    if not sp:
        return _fail("Espacio no encontrado.")

    total_seconds = max(0, int((end_at - start_at).total_seconds()))
    busy_seconds = 0
    for s, e, _ in busy_intervals_for_space(space_id=space_id, start_at=start_at, end_at=end_at):
        busy_seconds += int((e - s).total_seconds())

    logs = OccupancyLog.objects.filter(
        space_id=space_id,
        start_at__lt=end_at,
        end_at__gt=start_at,
    )
    measured_avg = None
    if logs.exists():
        # promedio ponderado por duración
        total_log_seconds = 0
        acc = 0
        for lg in logs:
            ls = max(lg.start_at, start_at)
            le = min(lg.end_at, end_at)
            dur = max(0, int((le - ls).total_seconds()))
            total_log_seconds += dur
            acc += dur * (lg.measured_count or 0)
        measured_avg = int(acc / total_log_seconds) if total_log_seconds else 0

    data = {
        "space_id": space_id,
        "window": {"start": start_at, "end": end_at},
        "capacity": sp.capacity,
        "scheduled_busy_seconds": busy_seconds,
        "scheduled_busy_ratio": (busy_seconds / total_seconds) if total_seconds else 0.0,
        "measured_avg": measured_avg,
    }
    return _ok(data)
