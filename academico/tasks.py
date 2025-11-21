 # apps/academico/tasks.py
from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.utils import timezone
from django.core.cache import cache

from .models import AcademicCalendarEvent, AcademicPeriod, Course, CourseSubject, TeacherAssignment

log = logging.getLogger(__name__)


@shared_task(name="academico.validate_period_integrity")
def validate_period_integrity() -> dict:
    """
    Garantiza **un solo período activo**:
    - Si hay 0 activos: no hace nada (puede ser intencional).
    - Si hay >1: mantiene activo el más reciente por start_date y desactiva el resto.
    """
    actives = list(AcademicPeriod.objects.filter(is_active=True).order_by("-start_date", "-id"))
    if len(actives) <= 1:
        return {"actives": len(actives), "fixed": 0}

    keep = actives[0]
    to_deactivate = [p.id for p in actives[1:]]
    with transaction.atomic():
        AcademicPeriod.objects.filter(id__in=to_deactivate).update(is_active=False)
    log.warning("Se desactivaron %s períodos activos, se mantiene %s", len(to_deactivate), keep.id)
    return {"actives": len(actives), "fixed": len(to_deactivate), "kept": keep.id}


@shared_task(name="academico.send_calendar_reminders")
def send_calendar_reminders(hours_ahead: int = 24) -> dict:
    """
    Busca eventos que comienzan dentro de las próximas `hours_ahead` horas y
    genera un log (o integración de notificaciones si está disponible).
    """
    now = timezone.now()
    window_start = now
    window_end = now + timedelta(hours=max(1, int(hours_ahead)))
    events = AcademicCalendarEvent.objects.filter(start__gte=window_start, start__lte=window_end)

    count = 0
    for e in events.select_related("period"):
        log.info("Recordatorio de evento próximo: [%s] %s (%s)", e.period.name, e.title, e.start)
        count += 1
    return {"reminders": count, "from": window_start.isoformat(), "to": window_end.isoformat()}


@shared_task(name="academico.precompute_teacher_loads")
def precompute_teacher_loads(period_id: int | None = None) -> dict:
    """
    Precálculo ligero de **carga docente** (cantidad de CourseSubject activos) para cache.
    Guarda en cache claves: `teacher_load:{period_id}:{teacher_id}`.
    """
    if period_id is None:
        active = AcademicPeriod.objects.filter(is_active=True).first()
        if not active:
            return {"cached": 0, "detail": "no-active-period"}
        period_id = active.id

    qs = CourseSubject.objects.filter(course__period_id=period_id, active=True).select_related("teacher")
    totals: dict[int, int] = {}
    for cs in qs:
        if cs.teacher_id:
            totals[cs.teacher_id] = totals.get(cs.teacher_id, 0) + 1

    for teacher_id, total in totals.items():
        cache.set(f"teacher_load:{period_id}:{teacher_id}", total, timeout=6 * 3600)

    log.info("Precálculo de carga docente cacheado para período %s (docentes=%s)", period_id, len(totals))
    return {"cached": len(totals), "period_id": period_id}


@shared_task(name="academico.close_enrollments_at_period_end")
def close_enrollments_at_period_end(period_id: int) -> dict:
    """
    **Delegado** a la app `matriculas` (si está instalada):
    cierra matrículas activas al terminar el período.
    """
    try:
        from matriculas.models import Enrollment
    except Exception:
        log.warning("App 'matriculas' no disponible; no se cierran matrículas.")
        return {"closed": 0, "detail": "matriculas-not-installed"}

    period = AcademicPeriod.objects.filter(id=period_id).first()
    if not period:
        return {"closed": 0, "detail": "period-not-found"}

    today = timezone.localdate()
    if today <= period.end_date:
        return {"closed": 0, "detail": "period-not-finished"}

    with transaction.atomic():
        qs = Enrollment.objects.filter(course__period_id=period.id, is_active=True)
        closed = 0
        for enr in qs.select_for_update().iterator():
            enr.is_active = False
            enr.end_date = period.end_date
            enr.save(update_fields=["is_active", "end_date"])
            closed += 1

    log.info("Matrículas cerradas al fin del período %s: %s", period.name, closed)
    return {"closed": closed, "period_id": period_id}


@shared_task(name="academico.nightly_consistency_checks")
def nightly_consistency_checks() -> dict:
    """
    Rutina nocturna: valida período único, pre-calcula cargas y agenda recordatorios.
    """
    r1 = validate_period_integrity()
    r2 = precompute_teacher_loads()
    r3 = send_calendar_reminders(hours_ahead=24)
    return {"validate_period_integrity": r1, "precompute_teacher_loads": r2, "send_calendar_reminders": r3}
