from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional

from django.apps import apps
from django.db import models
from django.db.models import Avg, Count, Max, Min, Q

from .models.domain import (
    Evaluation,
    EvaluationGrade,
    PeriodClosure,
)


# =========================================================
# Helpers
# =========================================================
def _id(obj_or_id):
    return getattr(obj_or_id, "id", obj_or_id)


def _get_enrollment_model():
    """
    Intenta resolver el modelo de matrículas desde la app nueva ('matriculas')
    y, si no existe, hace fallback a 'academico'.
    """
    for app_label in ("matriculas", "academico"):
        try:
            return apps.get_model(app_label, "Enrollment")
        except LookupError:
            continue
    return None


# =========================================================
# Selectores de Evaluations
# =========================================================
def evaluations_for(
    *,
    period=None,
    course_subject=None,
    published: Optional[bool] = None,
    locked: Optional[bool] = None,
):
    qs = Evaluation.objects.all()
    if period:
        qs = qs.filter(period_id=_id(period))
    if course_subject:
        qs = qs.filter(course_subject_id=_id(course_subject))
    if published is True:
        qs = qs.filter(is_published=True)
    elif published is False:
        qs = qs.filter(is_published=False)
    if locked is True:
        qs = qs.filter(is_locked=True)
    elif locked is False:
        qs = qs.filter(is_locked=False)
    return qs.select_related("period", "course_subject", "course_subject__course", "course_subject__subject")


def evaluation_by_id(evaluation_id: int) -> Evaluation:
    return evaluations_for().get(pk=evaluation_id)


def evaluations_weight_sum(*, period, course_subject, exclude: Optional[int] = None) -> Decimal:
    qs = Evaluation.objects.filter(period_id=_id(period), course_subject_id=_id(course_subject))
    if exclude:
        qs = qs.exclude(pk=exclude)
    return qs.aggregate(s=models.Sum("weight"))["s"] or Decimal("0.0")


# =========================================================
# Selectores de Grades
# =========================================================
def grades_for_evaluation(evaluation) -> models.QuerySet:
    return (
        EvaluationGrade.objects.filter(evaluation_id=_id(evaluation))
        .select_related("evaluation", "student")
    )


def grade_by_eval_and_student(evaluation, student) -> Optional[EvaluationGrade]:
    return (
        EvaluationGrade.objects.filter(evaluation_id=_id(evaluation), student_id=_id(student))
        .select_related("evaluation", "student")
        .first()
    )


@dataclass(frozen=True)
class EvalStats:
    count: int
    min: Optional[Decimal]
    max: Optional[Decimal]
    avg: Optional[Decimal]
    by_status: dict


def evaluation_stats(evaluation) -> EvalStats:
    qs = grades_for_evaluation(evaluation)
    agg = qs.aggregate(
        c=Count("id"),
        mn=Min("grade"),
        mx=Max("grade"),
        av=Avg("grade"),
    )
    statuses = dict(qs.values_list("status").annotate(c=Count("id")))
    return EvalStats(
        count=agg["c"] or 0,
        min=agg["mn"],
        max=agg["mx"],
        avg=agg["av"],
        by_status=statuses,
    )


# =========================================================
# Roster / alumnos esperados
# =========================================================
def roster_student_ids_for_course_subject(
    *,
    course_subject,
    period,
    active_only: bool = True,
) -> List[int]:
    """
    Obtiene los IDs de estudiantes para el curso del CourseSubject,
    en el período indicado. Usa el modelo Enrollment si está disponible.
    """
    Enrollment = _get_enrollment_model()
    if Enrollment is None:
        return []

    cs_id = _id(course_subject)
    cs = (
        apps.get_model("academico", "CourseSubject")
        .objects.select_related("course")
        .get(pk=cs_id)
    )
    course_id = cs.course_id

    qs = Enrollment.objects.filter(course_id=course_id)
    fields = [f.name for f in Enrollment._meta.fields]
    if active_only and "is_active" in fields:
        qs = qs.filter(is_active=True)
    else:
        qs = qs.filter(
            Q(start_date__lte=period.end_date) & (Q(end_date__isnull=True) | Q(end_date__gte=period.start_date))
        )

    return list(qs.values_list("student_id", flat=True))


# =========================================================
# Selectores de cierres de período
# =========================================================
def closure_for(course_subject, period) -> Optional[PeriodClosure]:
    return PeriodClosure.objects.filter(
        course_subject_id=_id(course_subject), period_id=_id(period)
    ).first()


def is_closed(course_subject, period) -> bool:
    c = closure_for(course_subject, period)
    return bool(c and c.is_closed)


# =========================================================
# Selectores de apoyo a reportes
# =========================================================
def evaluations_overview_for(course_subject, period):
    """
    Devuelve queryset con info básica, pensado para listados/tabla:
    id, title, type, date, weight, is_published, is_locked, avg_cache
    """
    return (
        Evaluation.objects.filter(
            course_subject_id=_id(course_subject),
            period_id=_id(period),
        )
        .values(
            "id",
            "title",
            "type",
            "date",
            "weight",
            "is_published",
            "is_locked",
            "avg_cache",
        )
        .order_by("date", "title")
    )
