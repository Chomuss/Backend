from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Prefetch

from .models.domain import (
    Room,
    BlockDefinition,
    TimetableEntry,
    TimetableException,
    VALID_DAYS,
)


# ======================================================
# Tipos de retorno
# ======================================================
@dataclass(frozen=True)
class EffectiveSlot:
    entry: TimetableEntry
    block: BlockDefinition
    room_id: int | None
    teacher_id: int | None
    cancelled: bool = False


# ======================================================
# Listados básicos
# ======================================================
def list_timetable_for_course_subject(*, course_subject_id: int, period_id: int):
    return (
        TimetableEntry.objects.filter(course_subject_id=course_subject_id, period_id=period_id, is_active=True)
        .select_related("block", "room", "teacher", "course_subject", "period")
        .order_by("day_of_week", "block__start_time")
    )


def list_timetable_for_teacher(*, teacher_id: int, period_id: int | None = None):
    qs = TimetableEntry.objects.filter(teacher_id=teacher_id, is_active=True)
    if period_id:
        qs = qs.filter(period_id=period_id)
    return qs.select_related("block", "room", "teacher", "course_subject", "period").order_by(
        "day_of_week", "block__start_time"
    )


def list_timetable_for_room(*, room_id: int, period_id: int | None = None):
    qs = TimetableEntry.objects.filter(room_id=room_id, is_active=True)
    if period_id:
        qs = qs.filter(period_id=period_id)
    return qs.select_related("block", "room", "teacher", "course_subject", "period").order_by(
        "day_of_week", "block__start_time"
    )


def week_grid_for_course_subject(*, course_subject_id: int, period_id: int):
    """
    Devuelve {day -> [TimetableEntry]} ordenado por hora.
    """
    out: dict[int, list[TimetableEntry]] = {d: [] for d in VALID_DAYS}
    for e in list_timetable_for_course_subject(course_subject_id=course_subject_id, period_id=period_id):
        out[e.day_of_week].append(e)
    return out


# ======================================================
# Cálculo “efectivo” aplicando excepciones en fecha
# ======================================================
def _apply_exceptions(entry: TimetableEntry, date) -> EffectiveSlot | None:
    """
    Aplica las ScheduleException del día. Si está CANCEL -> devuelve None.
    Si MOVE/ROOM/SUBSTITUTE, retorna EffectiveSlot con cambios.
    """
    ex_list = list(
        entry.exceptions.filter(date=date).select_related("new_block", "new_room", "substitute_teacher").order_by("id")
    )
    block = entry.block
    room_id = entry.room_id
    teacher_id = entry.teacher_id
    cancelled = False

    for ex in ex_list:
        if ex.action == "CANCEL":
            cancelled = True
        elif ex.action == "MOVE" and ex.new_block_id:
            block = ex.new_block
        elif ex.action == "ROOM":
            room_id = ex.new_room_id
        elif ex.action == "SUBSTITUTE":
            teacher_id = ex.substitute_teacher_id

    if cancelled:
        return None
    return EffectiveSlot(entry=entry, block=block, room_id=room_id, teacher_id=teacher_id, cancelled=False)


def effective_schedule_for_teacher_on(*, teacher_id: int, date):
    """
    Entradas efectivas (aplicando excepciones) de un docente en una fecha.
    """
    day = date.isoweekday()
    qs = (
        TimetableEntry.objects.filter(teacher_id=teacher_id, day_of_week=day, is_active=True)
        .select_related("block", "room", "teacher", "course_subject", "period")
        .prefetch_related(Prefetch("exceptions", queryset=TimetableException.objects.filter(date=date)))
        .order_by("block__start_time")
    )
    out: list[EffectiveSlot] = []
    for e in qs:
        eff = _apply_exceptions(e, date)
        if eff:
            out.append(eff)
    return out


def effective_schedule_for_course_subject_on(*, course_subject_id: int, period_id: int, date):
    day = date.isoweekday()
    qs = (
        TimetableEntry.objects.filter(course_subject_id=course_subject_id, period_id=period_id, day_of_week=day, is_active=True)
        .select_related("block", "room", "teacher", "course_subject", "period")
        .prefetch_related(Prefetch("exceptions", queryset=TimetableException.objects.filter(date=date)))
        .order_by("block__start_time")
    )
    out: list[EffectiveSlot] = []
    for e in qs:
        eff = _apply_exceptions(e, date)
        if eff:
            out.append(eff)
    return out


# ======================================================
# Salas libres
# ======================================================
def free_rooms_on(*, period_id: int, date, block_id: int):
    """
    Salas activas no ocupadas considerando excepciones MOVE/ROOM/CANCEL para esa fecha/bloque.
    """
    day = date.isoweekday()
    qs = (
        TimetableEntry.objects.filter(period_id=period_id, day_of_week=day, is_active=True)
        .select_related("block")
        .prefetch_related(Prefetch("exceptions", queryset=TimetableException.objects.filter(date=date)))
    )

    occupied: set[int] = set()
    for e in qs:
        eff = _apply_exceptions(e, date)
        if not eff:
            continue
        if eff.block_id == block_id and eff.room_id:
            occupied.add(eff.room_id)

    return Room.objects.filter(is_active=True).exclude(id__in=occupied).order_by("code", "name")
