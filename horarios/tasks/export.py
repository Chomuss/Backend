from __future__ import annotations

import csv
import io
import logging
from pathlib import Path

from django.conf import settings

from ..models.domain import TimetableEntry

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
def _rows_for_queryset(qs) -> list[list[str]]:
    rows = [["period", "day_of_week", "block", "start", "end", "course", "subject", "teacher", "room", "notes"]]
    qs = qs.select_related(
        "block", "room", "course_subject", "course_subject__course", "course_subject__subject", "teacher"
    ).order_by("period_id", "day_of_week", "block__start_time", "course_subject_id")

    for e in qs:
        course_label = getattr(e.course_subject.course, "label", f"C#{e.course_subject.course_id}")
        subject_name = getattr(e.course_subject.subject, "name", f"S#{e.course_subject.subject_id}")
        teacher = getattr(e.teacher, "username", "") if e.teacher_id else ""
        room = e.room.code if e.room_id else ""
        rows.append([
            str(e.period_id),
            str(e.day_of_week),
            e.block.code if e.block_id else "",
            str(e.block.start_time)[:5] if e.block_id else "",
            str(e.block.end_time)[:5] if e.block_id else "",
            course_label,
            subject_name,
            teacher,
            room,
            e.notes or "",
        ])
    return rows


def _write_csv(rows: list[list[str]], *, filename: str) -> str:
    outdir = Path(getattr(settings, "MEDIA_ROOT", ".")) / "exports" / "horarios"
    outdir.mkdir(parents=True, exist_ok=True)
    path = outdir / filename
    buf = io.StringIO()
    w = csv.writer(buf)
    for r in rows:
        w.writerow(r)
    data = "\ufeff" + buf.getvalue()
    path.write_text(data, encoding="utf-8")
    return str(path)


# ======================================================
# Tareas de exportación
# ======================================================
@shared_task(bind=True)
def export_by_teacher(self, teacher_id: int, period_id: int | None = None) -> str:
    """
    Exporta CSV del horario de un docente (opcionalmente filtrado por período).
    Retorna la ruta absoluta del archivo generado.
    """
    qs = TimetableEntry.objects.filter(teacher_id=teacher_id, is_active=True)
    if period_id:
        qs = qs.filter(period_id=period_id)
    rows = _rows_for_queryset(qs)
    filename = f"timetable_teacher_{teacher_id}" + (f"_p{period_id}" if period_id else "") + ".csv"
    path = _write_csv(rows, filename=filename)
    logger.info("[HORARIOS] Export teacher #%s -> %s", teacher_id, path)
    return path


@shared_task(bind=True)
def export_by_room(self, room_id: int, period_id: int | None = None) -> str:
    qs = TimetableEntry.objects.filter(room_id=room_id, is_active=True)
    if period_id:
        qs = qs.filter(period_id=period_id)
    rows = _rows_for_queryset(qs)
    filename = f"timetable_room_{room_id}" + (f"_p{period_id}" if period_id else "") + ".csv"
    path = _write_csv(rows, filename=filename)
    logger.info("[HORARIOS] Export room #%s -> %s", room_id, path)
    return path


@shared_task(bind=True)
def export_by_course_subject(self, course_subject_id: int, period_id: int | None = None) -> str:
    qs = TimetableEntry.objects.filter(course_subject_id=course_subject_id, is_active=True)
    if period_id:
        qs = qs.filter(period_id=period_id)
    rows = _rows_for_queryset(qs)
    filename = f"timetable_cs_{course_subject_id}" + (f"_p{period_id}" if period_id else "") + ".csv"
    path = _write_csv(rows, filename=filename)
    logger.info("[HORARIOS] Export course_subject #%s -> %s", course_subject_id, path)
    return path


@shared_task(bind=True)
def export_full_period(self, period_id: int) -> str:
    qs = TimetableEntry.objects.filter(period_id=period_id, is_active=True)
    rows = _rows_for_queryset(qs)
    filename = f"timetable_period_{period_id}.csv"
    path = _write_csv(rows, filename=filename)
    logger.info("[HORARIOS] Export full period %s -> %s", period_id, path)
    return path
