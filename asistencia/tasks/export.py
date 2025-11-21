from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from ..models.domain import AttendanceRecord, AttendanceSummary 


def _exports_dir() -> Path:
    base = Path(getattr(settings, "MEDIA_ROOT", ".")) / "exports" / "asistencia"
    base.mkdir(parents=True, exist_ok=True)
    return base


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def export_records_csv_task(
    self,
    period_id: Optional[int] = None,
    course_subject_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> dict:
    """
    Exporta registros de asistencia a CSV y retorna la ruta generada.
    """
    qs = AttendanceRecord.objects.select_related(
        "student",
        "session",
        "session__period",
        "session__course_subject",
        "session__course_subject__course",
        "session__course_subject__subject",
        "session__taken_by",
    )

    if period_id:
        qs = qs.filter(session__period_id=period_id)
    if course_subject_id:
        qs = qs.filter(session__course_subject_id=course_subject_id)
    if date_from:
        qs = qs.filter(session__date__gte=date_from)
    if date_to:
        qs = qs.filter(session__date__lte=date_to)

    out = _exports_dir() / f"attendance_records_{timezone.now():%Y%m%d_%H%M%S}.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "id",
                "date",
                "course",
                "subject",
                "student",
                "status",
                "minutes_late",
                "taken_by",
                "closed",
                "updated_at",
            ]
        )
        for r in qs.iterator():
            s = r.session
            w.writerow(
                [
                    r.id,
                    s.date.isoformat(),
                    str(s.course_subject.course),
                    str(s.course_subject.subject),
                    str(r.student),
                    r.get_status_display(),
                    r.minutes_late,
                    str(s.taken_by or "—"),
                    "yes" if s.is_closed else "no",
                    timezone.localtime(r.updated_at).strftime("%Y-%m-%d %H:%M"),
                ]
            )
    return {"path": str(out)}


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def export_summary_csv_task(
    self, period_id: Optional[int] = None, course_subject_id: Optional[int] = None
) -> dict:
    """
    Exporta resumen a CSV y retorna ruta.
    """
    qs = AttendanceSummary.objects.select_related("student", "course_subject", "period")
    if period_id:
        qs = qs.filter(period_id=period_id)
    if course_subject_id:
        qs = qs.filter(course_subject_id=course_subject_id)

    out = _exports_dir() / f"attendance_summary_{timezone.now():%Y%m%d_%H%M%S}.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "student",
                "course_subject",
                "period",
                "total",
                "presentes",
                "ausentes",
                "justificadas",
                "atrasos",
                "actualizado_en",
            ]
        )
        for s in qs.iterator():
            w.writerow(
                [
                    str(s.student),
                    str(s.course_subject),
                    str(s.period),
                    s.total,
                    s.presentes,
                    s.ausentes,
                    s.justificadas,
                    s.atrasos,
                    timezone.localtime(s.actualizado_en).strftime("%Y-%m-%d %H:%M"),
                ]
            )
    return {"path": str(out)}
