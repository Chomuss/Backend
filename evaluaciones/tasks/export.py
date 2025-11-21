from __future__ import annotations

import csv
import io
import os
import tempfile
from typing import Iterable

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMessage

from ..models.domain import Evaluation, EvaluationGrade


def _write_csv(rows: Iterable[list[str]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    for r in rows:
        w.writerow(r)
    data = "\ufeff" + buf.getvalue()
    return data.encode("utf-8")


def _persist_temp(content: bytes, prefix: str) -> str:
    base = getattr(settings, "MEDIA_ROOT", None) or tempfile.gettempdir()
    os.makedirs(base, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix=prefix, suffix=".csv", dir=base)
    with os.fdopen(fd, "wb") as f:
        f.write(content)
    return path


@shared_task(name="evaluaciones.export_evaluations_csv")
def export_evaluations_csv(course_subject_id: int, period_id: int, email_to: str | None = None) -> dict:
    """
    Exporta evaluaciones (metadatos) a CSV para un CS/Periodo.
    Si email_to se indica, envía por correo con archivo adjunto.
    """
    qs = Evaluation.objects.filter(course_subject_id=course_subject_id, period_id=period_id).order_by("date", "title")
    rows = [["evaluation_id", "title", "date", "weight", "is_published", "is_locked", "avg_cache"]]
    for e in qs.iterator():
        rows.append([e.id, e.title, str(e.date), str(e.weight), int(e.is_published), int(e.is_locked), str(e.avg_cache or "")])

    content = _write_csv(rows)
    path = _persist_temp(content, prefix=f"evals_{course_subject_id}_{period_id}_")
    if email_to:
        msg = EmailMessage(
            subject="Export Evaluaciones",
            body=f"Se adjunta export de evaluaciones (CS={course_subject_id} / Period={period_id}).",
            to=[email_to],
        )
        msg.attach(filename=os.path.basename(path), content=content, mimetype="text/csv")
        msg.send(fail_silently=True)
    return {"ok": True, "path": path}


@shared_task(name="evaluaciones.export_grades_csv")
def export_grades_csv(evaluation_id: int, email_to: str | None = None) -> dict:
    """
    Exporta las notas de una evaluación a CSV.
    """
    try:
        ev = Evaluation.objects.get(pk=evaluation_id)
    except Evaluation.DoesNotExist:
        return {"ok": False, "detail": "Evaluación no encontrada."}

    rows = [["evaluation_id", "student_id", "grade", "status", "comment"]]
    for g in EvaluationGrade.objects.filter(evaluation=ev).select_related("student").order_by("student_id").iterator():
        rows.append([ev.id, g.student_id, str(g.grade), g.status, g.comment])

    content = _write_csv(rows)
    path = _persist_temp(content, prefix=f"grades_{evaluation_id}_")
    if email_to:
        msg = EmailMessage(
            subject=f"Export Notas Evaluación #{evaluation_id}",
            body="Se adjunta export de notas.",
            to=[email_to],
        )
        msg.attach(filename=os.path.basename(path), content=content, mimetype="text/csv")
        msg.send(fail_silently=True)
    return {"ok": True, "path": path}
