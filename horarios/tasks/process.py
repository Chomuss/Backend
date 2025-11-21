from __future__ import annotations

import logging

from django.apps import apps
from django.db import transaction
from django.db.models import Q

from ..models.domain import Room, BlockDefinition, TimetableEntry

logger = logging.getLogger(__name__)

try:
    from celery import shared_task
except Exception: 
    def shared_task(*d, **kw):
        def inner(fn):
            return fn
        return inner


# ======================================================
# Helpers
# ======================================================
def _room_is_free(*, room_id: int, period_id: int, day_of_week: int, block_id: int) -> bool:
    return not TimetableEntry.objects.filter(
        period_id=period_id, day_of_week=day_of_week, block_id=block_id, room_id=room_id, is_active=True
    ).exists()


def _first_available_room(*, period_id: int, day_of_week: int, block_id: int) -> int | None:
    for rid in Room.objects.filter(is_active=True).values_list("id", flat=True).order_by("code"):
        if _room_is_free(room_id=rid, period_id=period_id, day_of_week=day_of_week, block_id=block_id):
            return rid
    return None


def _teacher_for_course_subject(cs_id: int) -> int | None:
    """
    Busca un docente por TeacherAssignment (si existe) o por atributo 'teacher'
    en CourseSubject (si el modelo lo tuviera).
    """
    try:
        CourseSubject = apps.get_model("academico", "CourseSubject")
        obj = CourseSubject.objects.select_related("course").filter(id=cs_id).first()
        if not obj:
            return None
        
        try:
            from academico.models import TeacherAssignment 
            from django.utils.timezone import now
            today = now().date()
            ta = (
                TeacherAssignment.objects.filter(
                    course_subject_id=cs_id,
                    start_date__lte=today
                )
                .filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
                .first()
            )
            if ta:
                return getattr(ta, "teacher_id", None)
        except Exception:
            pass

        return getattr(obj, "teacher_id", None)
    except Exception:
        return None


# ======================================================
# Tareas
# ======================================================
@shared_task(bind=True, ignore_result=True)
@transaction.atomic
def auto_assign_rooms(self, period_id: int):
    """
    Asigna automáticamente salas a entradas sin sala para un período,
    evitando colisiones simples por bloque/día.
    """
    pending = (
        TimetableEntry.objects.select_for_update(skip_locked=True)
        .filter(period_id=period_id, is_active=True, room_id__isnull=True)
        .order_by("day_of_week", "block_id")
    )
    n = 0
    for e in pending:
        rid = _first_available_room(period_id=e.period_id, day_of_week=e.day_of_week, block_id=e.block_id)
        if rid:
            TimetableEntry.objects.filter(pk=e.pk).update(room_id=rid)
            n += 1
    logger.info("[HORARIOS] auto_assign_rooms(period=%s): asignadas %s salas.", period_id, n)


@shared_task(bind=True, ignore_result=True)
@transaction.atomic
def sync_teachers_from_assignments(self, period_id: int):
    """
    Completa el docente en entries sin teacher, consultando TeacherAssignment (si existe).
    """
    pending = (
        TimetableEntry.objects.select_for_update(skip_locked=True)
        .filter(period_id=period_id, is_active=True, teacher_id__isnull=True)
        .order_by("day_of_week", "block_id")
    )
    n = 0
    for e in pending:
        tid = _teacher_for_course_subject(e.course_subject_id)
        if tid:
            TimetableEntry.objects.filter(pk=e.pk).update(teacher_id=tid)
            n += 1

    logger.info("[HORARIOS] sync_teachers_from_assignments(period=%s): actualizados %s docentes.", period_id, n)


@shared_task(bind=True, ignore_result=True)
def repair_block_minutes(self):
    """
    Ajusta 'minutes' en todos los bloques si están vacíos o inconsistentes.
    """
    updated = 0
    for b in BlockDefinition.objects.all():
        if not b.start_time or not b.end_time:
            continue
        mins = (b.end_time.hour * 60 + b.end_time.minute) - (b.start_time.hour * 60 + b.start_time.minute)
        if mins > 0 and b.minutes != mins:
            BlockDefinition.objects.filter(pk=b.pk).update(minutes=mins)
            updated += 1
    logger.info("[HORARIOS] repair_block_minutes: %s bloques normalizados.", updated)
