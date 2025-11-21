from __future__ import annotations

import logging
from datetime import timedelta

from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.utils.timezone import now, localtime

from models.domain import BlockDefinition, TimetableEntry, TimetableException

logger = logging.getLogger(__name__)


# ======================================================
# Helpers
# ======================================================
def _minutes_between(t0, t1) -> int:
    return int((timedelta(hours=t1.hour, minutes=t1.minute) - timedelta(hours=t0.hour, minutes=t0.minute)).total_seconds() // 60)


def _conflicts_for_entry(entry: TimetableEntry) -> dict[str, list[int]]:
    """
    Detecta conflictos simples para el horario dado:
      - Mismo período + día + bloque y mismo docente
      - Mismo período + día + bloque y misma sala
    Retorna listas de IDs de TimetableEntry conflictivos por tipo.
    (Se excluye el propio entry).
    """
    qs = (
        TimetableEntry.objects.filter(
            period_id=entry.period_id,
            day_of_week=entry.day_of_week,
            block_id=entry.block_id,
            is_active=True,
        )
        .exclude(pk=entry.pk)
    )

    out = {"teacher": [], "room": []}
    if entry.teacher_id:
        out["teacher"] = list(qs.filter(teacher_id=entry.teacher_id).values_list("id", flat=True))
    if entry.room_id:
        out["room"] = list(qs.filter(room_id=entry.room_id).values_list("id", flat=True))
    return out


# ======================================================
# BlockDefinition: normaliza minutos
# ======================================================
@receiver(post_save, sender=BlockDefinition)
def block_fill_minutes(sender, instance: BlockDefinition, created: bool, **kwargs):
    """
    Asegura que 'minutes' esté relleno si no se indicó.
    """
    if instance.minutes in (None, 0) and instance.start_time and instance.end_time:
        mins = _minutes_between(instance.start_time, instance.end_time)
        if mins > 0:
            BlockDefinition.objects.filter(pk=instance.pk).update(minutes=mins)
            logger.info("[HORARIOS] Minutos calculados para bloque %s: %s", instance.code, mins)


# ======================================================
# TimetableEntry: chequeo de conflictos
# ======================================================
@receiver(post_save, sender=TimetableEntry)
def entry_check_conflicts_on_save(sender, instance: TimetableEntry, created: bool, **kwargs):
    """
    Loguea conflictos simples cuando se crea/actualiza un horario.
    No bloquea la operación (para eso están los validators/commands),
    pero deja trazabilidad clara.
    """
    conflicts = _conflicts_for_entry(instance)
    if conflicts["teacher"]:
        logger.warning(
            "[HORARIOS] Conflicto DOCENTE en entry #%s (period=%s, dow=%s, block=%s). Collide with IDs: %s",
            instance.id, instance.period_id, instance.day_of_week, instance.block_id, conflicts["teacher"],
        )
    if conflicts["room"]:
        logger.warning(
            "[HORARIOS] Conflicto SALA en entry #%s (period=%s, dow=%s, block=%s). Collide with IDs: %s",
            instance.id, instance.period_id, instance.day_of_week, instance.block_id, conflicts["room"],
        )


@receiver(post_delete, sender=TimetableEntry)
def entry_after_delete(sender, instance: TimetableEntry, **kwargs):
    """
    Trazabilidad para auditoría simple.
    """
    logger.info(
        "[HORARIOS] Eliminado entry #%s (period=%s, cs=%s, block=%s, dow=%s)",
        instance.id, instance.period_id, instance.course_subject_id, instance.block_id, instance.day_of_week,
    )


# ======================================================
# ScheduleException: trazabilidad y sanity checks básicos
# ======================================================
@receiver(post_save, sender=TimetableException)
def exception_on_save(sender, instance: TimetableException, created: bool, **kwargs):
    """
    Cuando se crea/actualiza una excepción, registramos un log claro.
    """
    ts = localtime(instance.created_at).isoformat() if instance.created_at else now().isoformat()
    logger.info(
        "[HORARIOS] Excepción %s (action=%s) para entry #%s en %s (new_block=%s new_room=%s sub_teacher=%s).",
        f"#{instance.id}", instance.action, instance.timetable_id, ts,
        instance.new_block_id or "-", instance.new_room_id or "-", instance.substitute_teacher_id or "-",
    )
