from __future__ import annotations

from datetime import date as date_cls
from typing import Optional

from celery import shared_task
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from academico import models

from ..models.domain import AttendanceRecord, AttendanceSession, AttendanceStatus, AttendanceSummary


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def close_expired_sessions_task(self, on_or_before: Optional[str] = None) -> dict:
    """
    Cierra todas las sesiones abiertas con fecha <= on_or_before (YYYY-MM-DD).
    Si no se indica, usa la fecha de hoy (zona local).
    """
    try:
        target_date = timezone.localdate() if not on_or_before else date_cls.fromisoformat(on_or_before)
    except Exception:
        target_date = timezone.localdate()

    qs = AttendanceSession.objects.filter(is_closed=False, date__lte=target_date)
    total = qs.count()
    closed = 0

    with transaction.atomic():
        for s in qs.select_for_update().iterator():
            s.is_closed = True
            s.closed_at = timezone.now()
            s.save(update_fields=["is_closed", "closed_at"])
            closed += 1

    return {"total_open": total, "closed": closed, "target_date": str(target_date)}


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def recompute_summaries_task(
    self,
    period_id: Optional[int] = None,
    course_subject_id: Optional[int] = None,
    student_id: Optional[int] = None,
) -> dict:
    """
    Recalcula AttendanceSummary para el filtro indicado (o todo).
    """
    rec_qs = AttendanceRecord.objects.select_related(
        "session", "session__period", "session__course_subject"
    )
    if period_id:
        rec_qs = rec_qs.filter(session__period_id=period_id)
    if course_subject_id:
        rec_qs = rec_qs.filter(session__course_subject_id=course_subject_id)
    if student_id:
        rec_qs = rec_qs.filter(student_id=student_id)

    agg = (
        rec_qs.values("student_id", "session__course_subject_id", "session__period_id")
        .annotate(
            total=Count("id"),
            presentes=Count("id", filter=Q(status=AttendanceStatus.PRESENTE)),
            ausentes=Count("id", filter=Q(status=AttendanceStatus.AUSENTE)),
            justificadas=Count("id", filter=Q(status=AttendanceStatus.JUSTIFICADA)),
            atrasos=Count("id", filter=Q(status=AttendanceStatus.ATRASO)),
        )
        .iterator()
    )

    updated = 0
    with transaction.atomic():
        for row in agg:
            summary, _ = AttendanceSummary.objects.get_or_create(
                student_id=row["student_id"],
                course_subject_id=row["session__course_subject_id"],
                period_id=row["session__period_id"],
            )
            summary.total = row["total"]
            summary.presentes = row["presentes"]
            summary.ausentes = row["ausentes"]
            summary.justificadas = row["justificadas"]
            summary.atrasos = row["atrasos"]
            summary.actualizado_en = timezone.now()
            summary.save()
            updated += 1

    return {"updated": updated}


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def nightly_integrity_checks_task(self) -> dict:
    """
    Validaciones nocturnas:
      - Duplicados por (session, student)
      - Registros 'Justificada' sin justificación aprobada
      - Justificaciones vinculadas a otra sesión
    Solo reporta (no corrige).
    """
    issues = {"duplicates": 0, "just_missing": 0, "just_session_mismatch": 0}

    # 1) Duplicados
    dup = (
        AttendanceRecord.objects.values("session_id", "student_id")
        .annotate(n=Count("id"))
        .filter(n__gt=1)
        .count()
    )
    issues["duplicates"] = dup

    # 2) Justificada sin evidencia aprobada
    just_missing = AttendanceRecord.objects.filter(
        status=AttendanceStatus.JUSTIFICADA
    ).filter(Q(justification__isnull=True) | ~Q(justification__status="APR")).count()
    issues["just_missing"] = just_missing

    # 3) Justificación con sesión distinta
    just_mismatch = AttendanceRecord.objects.filter(
        justification__isnull=False, justification__session__isnull=False
    ).exclude(session_id=models.F("justification__session_id")).count()
    issues["just_session_mismatch"] = just_mismatch

    return issues
