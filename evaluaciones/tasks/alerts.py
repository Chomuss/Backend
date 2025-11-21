from __future__ import annotations

from statistics import mean

from celery import shared_task
from django.db import models
from django.utils import timezone

from ..models.domain import Evaluation, EvaluationGrade


@shared_task(name="evaluaciones.alert_overweight_evals")
def alert_overweight_evals() -> dict:
    """
    Detecta Curso–Asignatura/Periodo con sumatoria de ponderaciones > 100%.
    Retorna un resumen. (Hook para enviar notificaciones si tienes app de notificaciones)
    """
    from django.db.models import Sum

    probs = []
    base = (
        Evaluation.objects.values("course_subject_id", "period_id")
        .annotate(total=Sum("weight"))
        .filter(total__gt=100)
    )
    for row in base:
        probs.append({"course_subject": row["course_subject_id"], "period": row["period_id"], "total": float(row["total"])})
    return {"count": len(probs), "items": probs}


@shared_task(name="evaluaciones.alert_missing_grades")
def alert_missing_grades(days: int = 7) -> dict:
    """
    Eval. publicadas hace 'days' días sin ninguna nota → alerta a docente (hook notificación).
    """
    since = timezone.localdate() - timezone.timedelta(days=days)
    qs = Evaluation.objects.filter(is_published=True, date__lte=since).annotate(gc=models.Count("grades"))
    items = []
    for e in qs.filter(gc=0):
        items.append({"evaluation": e.id, "title": e.title, "date": str(e.date)})
    return {"count": len(items), "items": items}


@shared_task(name="evaluaciones.alert_outlier_grades")
def alert_outlier_grades(evaluation_id: int, z_low: float = -2.0, z_high: float = 2.0) -> dict:
    """
    Outliers simples por z-score (rudimentario) en una evaluación.
    """
    try:
        ev = Evaluation.objects.get(pk=evaluation_id)
    except Evaluation.DoesNotExist:
        return {"ok": False, "detail": "Evaluación no encontrada."}

    grades = list(EvaluationGrade.objects.filter(evaluation=ev).values_list("grade", flat=True))
    if len(grades) < 5:
        return {"ok": True, "detail": "Muestra pequeña (<5), sin análisis."}

    avg = mean([float(g) for g in grades])
    std = (sum((float(g) - avg) ** 2 for g in grades) / (len(grades) - 1)) ** 0.5 or 1.0

    outliers = []
    for g in EvaluationGrade.objects.filter(evaluation=ev).select_related("student").iterator():
        z = (float(g.grade) - avg) / std
        if z < z_low or z > z_high:
            outliers.append(
                {"student": g.student_id, "grade": float(g.grade), "z": round(z, 2)}
            )
    return {"ok": True, "avg": round(avg, 2), "std": round(std, 2), "outliers": outliers}
