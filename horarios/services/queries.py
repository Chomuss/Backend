from __future__ import annotations

from django.db.models import Prefetch


from ..models.domain import (
    TimetableEntry,
    TimetableException,
)


# ======================================================
# Consultas de bajo nivel reutilizables
# ======================================================
def entries_for_day(*, period_id: int, day_of_week: int):
    return (
        TimetableEntry.objects.filter(period_id=period_id, day_of_week=day_of_week, is_active=True)
        .select_related("block", "room", "teacher", "course_subject")
        .order_by("block__start_time")
    )


def entries_for_day_with_exceptions(*, period_id: int, day_of_week: int, date):
    return entries_for_day(period_id=period_id, day_of_week=day_of_week).prefetch_related(
        Prefetch("exceptions", queryset=TimetableException.objects.filter(date=date))
    )


def occupied_room_ids(*, period_id: int, day_of_week: int, block_id: int, date=None) -> set[int]:
    """
    Retorna IDs de salas ocupadas para un día/bloque. Si hay fecha, considera excepciones.
    """
    ids: set[int] = set()
    if date is None:
        for e in entries_for_day(period_id=period_id, day_of_week=day_of_week).filter(block_id=block_id):
            if e.room_id:
                ids.add(e.room_id)
        return ids

    qs = entries_for_day_with_exceptions(period_id=period_id, day_of_week=day_of_week, date=date)
    from ..selectors import _apply_exceptions
    for e in qs:
        eff = _apply_exceptions(e, date)
        if eff and eff.block_id == block_id and eff.room_id:
            ids.add(eff.room_id)
    return ids


def teacher_entries_on(*, teacher_id: int, date):
    day = date.isoweekday()
    return (
        TimetableEntry.objects
        .filter(teacher_id=teacher_id, day_of_week=day, is_active=True)
        .select_related("block", "room", "teacher", "course_subject", "period")
        .prefetch_related(
            Prefetch("exceptions", queryset=TimetableException.objects.filter(date=date))
        )
        .order_by("block__start_time")
    )