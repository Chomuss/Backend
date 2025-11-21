from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.db import models
from django.utils.timezone import now

from .models.domain import TimetableEntry, TimetableException, Room, BlockDefinition

User = get_user_model()


# ======================================================
# Helpers de identidad
# ======================================================
def is_staffish(user: Any) -> bool:
    return bool(getattr(user, "is_staff", False) or getattr(user, "is_superuser", False))


def _is_teacher_assigned(user: Any, course_subject_id: int) -> bool:
    """
    ¿El usuario está asignado como docente al CourseSubject?
    Usa academico.TeacherAssignment si existe; de lo contrario, sólo staff.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if is_staffish(user):
        return True

    try:
        from academico.models import TeacherAssignment
    except Exception:
        return False

    today = now().date()
    return (
        TeacherAssignment.objects.filter(
            teacher=user,
            course_subject_id=course_subject_id,
            start_date__lte=today,
        )
        .filter(models.Q(end_date__isnull=True) | models.Q(end_date__gte=today))
        .exists()
    )


# ======================================================
# Políticas de acceso por tipo de recurso
# ======================================================
def can_view_room(user: Any, room: Room | None = None) -> bool:
    return bool(getattr(user, "is_authenticated", False))


def can_edit_room(user: Any, room: Room | None = None) -> bool:
    return is_staffish(user)


def can_view_block(user: Any, block: BlockDefinition | None = None) -> bool:
    return bool(getattr(user, "is_authenticated", False))


def can_edit_block(user: Any, block: BlockDefinition | None = None) -> bool:
    return is_staffish(user)


def can_view_entry(user: Any, entry: TimetableEntry) -> bool:
    """
    Lectura: autenticados (horarios suelen ser visibles internamente).
    Si quieres abrir público, ajusta aquí.
    """
    return bool(getattr(user, "is_authenticated", False))


def can_edit_entry(user: Any, entry: TimetableEntry) -> bool:
    """
    Edición: staff o docente asignado a ese CourseSubject.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if is_staffish(user):
        return True
    return _is_teacher_assigned(user, entry.course_subject_id)


def can_apply_exception(user: Any, exc_or_entry: TimetableException | TimetableEntry) -> bool:
    """
    Misma regla de edición que TimetableEntry.
    """
    entry = exc_or_entry if isinstance(exc_or_entry, TimetableEntry) else exc_or_entry.timetable
    return can_edit_entry(user, entry)
