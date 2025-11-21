from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..models.domain import (
    BlockDefinition,
    TimetableEntry,
    TimetableException,
    VALID_DAYS,
    EXC_ACTIONS,
)


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    detail: str | None = None


# ---------------------------
# Validaciones básicas
# ---------------------------
def validate_block_times(start_time, end_time) -> ValidationResult:
    if not start_time or not end_time:
        return ValidationResult(False, "Debe indicar hora de inicio y término.")
    if start_time >= end_time:
        return ValidationResult(False, "La hora de inicio debe ser menor a la de término.")
    return ValidationResult(True)


def validate_room_payload(*, code: str, capacity: int | None = None) -> ValidationResult:
    if not code or not code.strip():
        return ValidationResult(False, "El código de sala es obligatorio.")
    if capacity is not None and capacity < 0:
        return ValidationResult(False, "La capacidad no puede ser negativa.")
    return ValidationResult(True)


def _period_matches_course_subject(period_id: int, course_subject: Any) -> bool:
    try:
        cs_period_id = getattr(course_subject.course, "period_id", None)
        return (cs_period_id is None) or (cs_period_id == period_id)
    except Exception:
        return True


def validate_timetable_payload(
    *,
    period_id: int,
    course_subject: Any,
    day_of_week: int,
    block: BlockDefinition,
    teacher_id: int | None,
    room_id: int | None,
    instance_id: int | None = None,
) -> ValidationResult:
    if day_of_week not in VALID_DAYS:
        return ValidationResult(False, "day_of_week debe estar entre 1 (lunes) y 7 (domingo).")
    if not _period_matches_course_subject(period_id, course_subject):
        return ValidationResult(False, "El período no coincide con el del Curso–Asignatura.")

    exists_cs = TimetableEntry.objects.filter(
        period_id=period_id, course_subject=course_subject, day_of_week=day_of_week, block=block, is_active=True
    )
    if instance_id:
        exists_cs = exists_cs.exclude(id=instance_id)
    if exists_cs.exists():
        return ValidationResult(False, "Ya existe un bloque activo para ese Curso–Asignatura en ese día/bloque.")

    if room_id:
        exists_room = TimetableEntry.objects.filter(
            period_id=period_id, day_of_week=day_of_week, block=block, room_id=room_id, is_active=True
        )
        if instance_id:
            exists_room = exists_room.exclude(id=instance_id)
        if exists_room.exists():
            return ValidationResult(False, "La sala ya está ocupada en ese día/bloque.")

    if teacher_id:
        exists_teacher = TimetableEntry.objects.filter(
            period_id=period_id, day_of_week=day_of_week, block=block, teacher_id=teacher_id, is_active=True
        )
        if instance_id:
            exists_teacher = exists_teacher.exclude(id=instance_id)
        if exists_teacher.exists():
            return ValidationResult(False, "El docente ya tiene asignado un bloque en ese día/bloque.")

    return ValidationResult(True)


def validate_exception_payload(
    *,
    timetable: TimetableEntry,
    date,
    action: str,
    new_block: BlockDefinition | None = None,
    new_room_id: int | None = None,
    substitute_teacher_id: int | None = None,
) -> ValidationResult:
    if action not in EXC_ACTIONS:
        return ValidationResult(False, "Acción de excepción inválida.")

    if TimetableException.objects.filter(timetable=timetable, date=date, action=action).exists():
        return ValidationResult(False, "Ya existe una excepción con esa acción en esa fecha.")

    if action == "MOVE":
        if not new_block:
            return ValidationResult(False, "Para MOVE debe indicar new_block.")
        
        coll = TimetableEntry.objects.filter(
            period_id=timetable.period_id,
            day_of_week=timetable.day_of_week,
            block=new_block,
            is_active=True,
        )
        if timetable.room_id:
            if coll.filter(room_id=timetable.room_id).exclude(id=timetable.id).exists():
                return ValidationResult(False, "Colisión de sala en el bloque destino.")
        if timetable.teacher_id:
            if coll.filter(teacher_id=timetable.teacher_id).exclude(id=timetable.id).exists():
                return ValidationResult(False, "Colisión de docente en el bloque destino.")

    elif action == "ROOM":
        if not new_room_id:
            return ValidationResult(False, "Para ROOM debe indicar new_room.")
        coll = TimetableEntry.objects.filter(
            period_id=timetable.period_id,
            day_of_week=timetable.day_of_week,
            block=timetable.block,
            room_id=new_room_id,
            is_active=True,
        ).exclude(id=timetable.id)
        if coll.exists():
            return ValidationResult(False, "La nueva sala ya está ocupada en ese bloque.")

    elif action == "SUBSTITUTE":
        if not substitute_teacher_id:
            return ValidationResult(False, "Para SUBSTITUTE debe indicar substitute_teacher.")
        coll = TimetableEntry.objects.filter(
            period_id=timetable.period_id,
            day_of_week=timetable.day_of_week,
            block=timetable.block,
            teacher_id=substitute_teacher_id,
            is_active=True,
        ).exclude(id=timetable.id)
        if coll.exists():
            return ValidationResult(False, "El docente sustituto ya tiene clase en ese bloque.")

    return ValidationResult(True)
