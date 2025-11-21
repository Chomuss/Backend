from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import transaction

from ..models.domain import (
    Room,
    BlockDefinition,
    TimetableEntry,
    TimetableException,
)
from .validators import (
    validate_block_times,
    validate_room_payload,
    validate_timetable_payload,
    validate_exception_payload,
)


@dataclass(frozen=True)
class CommandResult:
    ok: bool
    data: Any | None = None
    detail: str | None = None
    code: str | None = None


# ======================================================
# Rooms
# ======================================================
@transaction.atomic
def upsert_room(*, code: str, name: str, capacity: int = 0, features: dict | None = None, is_active: bool = True, notes: str = "") -> CommandResult:
    v = validate_room_payload(code=code, capacity=capacity)
    if not v.ok:
        return CommandResult(False, detail=v.detail, code="invalid_room")

    obj, created = Room.objects.get_or_create(code=code, defaults={"name": name})
    obj.name = name
    obj.capacity = capacity
    obj.features = features or {}
    obj.is_active = is_active
    obj.notes = notes
    obj.save()
    return CommandResult(True, data=obj, code="created" if created else "updated")


# ======================================================
# Blocks
# ======================================================
@transaction.atomic
def create_block(*, code: str, start_time, end_time, minutes: int | None = None, is_active: bool = True, notes: str = "") -> CommandResult:
    v = validate_block_times(start_time, end_time)
    if not v.ok:
        return CommandResult(False, detail=v.detail, code="invalid_time")
    if BlockDefinition.objects.filter(code=code).exists():
        return CommandResult(False, detail="El código de bloque ya existe.", code="duplicate")
    obj = BlockDefinition(code=code, start_time=start_time, end_time=end_time, minutes=minutes or 0, is_active=is_active, notes=notes)
    obj.full_clean()
    obj.save()
    return CommandResult(True, data=obj)


@transaction.atomic
def update_block(*, block_id: int, **patch) -> CommandResult:
    try:
        obj = BlockDefinition.objects.get(id=block_id)
    except BlockDefinition.DoesNotExist:
        return CommandResult(False, detail="Bloque no encontrado.", code="not_found")

    if "start_time" in patch or "end_time" in patch:
        v = validate_block_times(patch.get("start_time", obj.start_time), patch.get("end_time", obj.end_time))
        if not v.ok:
            return CommandResult(False, detail=v.detail, code="invalid_time")

    for f, val in patch.items():
        setattr(obj, f, val)
    obj.full_clean()
    obj.save()
    return CommandResult(True, data=obj)


# ======================================================
# Timetable entries
# ======================================================
@transaction.atomic
def create_entry(
    *,
    period_id: int,
    course_subject: Any,
    day_of_week: int,
    block: BlockDefinition,
    room_id: int | None = None,
    teacher_id: int | None = None,
    color: str = "",
    notes: str = "",
) -> CommandResult:
    v = validate_timetable_payload(
        period_id=period_id,
        course_subject=course_subject,
        day_of_week=day_of_week,
        block=block,
        teacher_id=teacher_id,
        room_id=room_id,
        instance_id=None,
    )
    if not v.ok:
        return CommandResult(False, detail=v.detail, code="invalid_payload")

    obj = TimetableEntry(
        period_id=period_id,
        course_subject=course_subject,
        day_of_week=day_of_week,
        block=block,
        room_id=room_id,
        teacher_id=teacher_id,
        color=color,
        notes=notes,
        is_active=True,
    )
    obj.full_clean()
    obj.save()
    return CommandResult(True, data=obj)


@transaction.atomic
def update_entry(*, entry_id: int, **patch) -> CommandResult:
    try:
        obj = TimetableEntry.objects.select_related("block", "course_subject").get(id=entry_id)
    except TimetableEntry.DoesNotExist:
        return CommandResult(False, detail="Entrada no encontrada.", code="not_found")

    # Valores futuros para validar
    period_id = patch.get("period_id", obj.period_id)
    course_subject = patch.get("course_subject", obj.course_subject)
    day_of_week = patch.get("day_of_week", obj.day_of_week)
    block = patch.get("block", obj.block)
    teacher_id = patch.get("teacher_id", obj.teacher_id)
    room_id = patch.get("room_id", obj.room_id)

    v = validate_timetable_payload(
        period_id=period_id,
        course_subject=course_subject,
        day_of_week=day_of_week,
        block=block,
        teacher_id=teacher_id,
        room_id=room_id,
        instance_id=obj.id,
    )
    if not v.ok:
        return CommandResult(False, detail=v.detail, code="invalid_payload")

    for f, val in patch.items():
        setattr(obj, f, val)
    obj.full_clean()
    obj.save()
    return CommandResult(True, data=obj)


@transaction.atomic
def set_entry_active(*, entry_id: int, active: bool) -> CommandResult:
    try:
        obj = TimetableEntry.objects.get(id=entry_id)
    except TimetableEntry.DoesNotExist:
        return CommandResult(False, detail="Entrada no encontrada.", code="not_found")
    obj.is_active = active
    obj.save(update_fields=["is_active", "updated_at"])
    return CommandResult(True, data=obj)


# Bulk
@transaction.atomic
def bulk_assign(entries: list[dict]) -> CommandResult:
    """
    entries: [{period_id, course_subject, day_of_week, block, room_id?, teacher_id?, color?, notes?}, ...]
    """
    created_ids: list[int] = []
    errors: list[dict] = []

    for i, payload in enumerate(entries):
        res = create_entry(**payload)
        if not res.ok:
            errors.append({"index": i, "detail": res.detail, "code": res.code})
            continue
        created_ids.append(res.data.id)

    return CommandResult(True if not errors else False, data={"created_ids": created_ids, "errors": errors})


# Reasignaciones directas
@transaction.atomic
def reassign_teacher(*, entry_id: int, teacher_id: int | None) -> CommandResult:
    return update_entry(entry_id=entry_id, teacher_id=teacher_id)


@transaction.atomic
def reassign_room(*, entry_id: int, room_id: int | None) -> CommandResult:
    return update_entry(entry_id=entry_id, room_id=room_id)


# ======================================================
# Excepciones (acciones puntuales)
# ======================================================
@transaction.atomic
def apply_exception(
    *,
    entry_id: int,
    date,
    action: str,
    reason: str = "",
    new_block_id: int | None = None,
    new_room_id: int | None = None,
    substitute_teacher_id: int | None = None,
) -> CommandResult:
    try:
        entry = TimetableEntry.objects.select_related("block").get(id=entry_id)
    except TimetableEntry.DoesNotExist:
        return CommandResult(False, detail="Entrada no encontrada.", code="not_found")

    new_block = None
    if action == "MOVE" and new_block_id:
        try:
            new_block = BlockDefinition.objects.get(id=new_block_id)
        except BlockDefinition.DoesNotExist:
            return CommandResult(False, detail="new_block no existe.", code="invalid_block")

    v = validate_exception_payload(
        timetable=entry,
        date=date,
        action=action,
        new_block=new_block,
        new_room_id=new_room_id,
        substitute_teacher_id=substitute_teacher_id,
    )
    if not v.ok:
        return CommandResult(False, detail=v.detail, code="invalid_exception")

    exc = TimetableException.objects.create(
        timetable=entry,
        date=date,
        action=action,
        reason=reason or "",
        new_block=new_block,
        new_room_id=new_room_id,
        substitute_teacher_id=substitute_teacher_id,
    )
    return CommandResult(True, data=exc)


# Atajos semánticos
def cancel_class_on(*, entry_id: int, date, reason: str = "") -> CommandResult:
    return apply_exception(entry_id=entry_id, date=date, action="CANCEL", reason=reason)


def move_class_on(*, entry_id: int, date, new_block_id: int, reason: str = "") -> CommandResult:
    return apply_exception(entry_id=entry_id, date=date, action="MOVE", new_block_id=new_block_id, reason=reason)


def change_room_on(*, entry_id: int, date, new_room_id: int, reason: str = "") -> CommandResult:
    return apply_exception(entry_id=entry_id, date=date, action="ROOM", new_room_id=new_room_id, reason=reason)


def substitute_teacher_on(*, entry_id: int, date, substitute_teacher_id: int, reason: str = "") -> CommandResult:
    return apply_exception(entry_id=entry_id, date=date, action="SUBSTITUTE", substitute_teacher_id=substitute_teacher_id, reason=reason)
