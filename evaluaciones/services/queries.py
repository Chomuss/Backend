from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional

from django.db import transaction

from ..models.domain import EvaluationGrade, GradeStatus
from ..selectors import (
    evaluation_by_id,
    evaluation_stats,
    evaluations_for,
    evaluations_overview_for,
    evaluations_weight_sum,
    grade_by_eval_and_student,
    grades_for_evaluation,
    is_closed,
    roster_student_ids_for_course_subject,
)


# =========================================================
# Tipos de retorno convenientes
# =========================================================
@dataclass(frozen=True)
class WeightedItem:
    evaluation_id: int
    title: str
    weight: Decimal
    grade: Optional[Decimal] 


@dataclass(frozen=True)
class TranscriptResult:
    items: List[WeightedItem]
    count_valid: int
    weight_sum: Decimal
    weighted_average: Optional[Decimal]


# =========================================================
# Consultas de lectura / agregados
# =========================================================
def evaluation_overview(evaluation_id: int) -> dict:
    """
    Resumen de una evaluación (metadata + stats).
    """
    ev = evaluation_by_id(evaluation_id)
    stats = evaluation_stats(evaluation_id)
    weight_sum = evaluations_weight_sum(
        period=ev.period, course_subject=ev.course_subject, exclude=ev.id
    )
    remaining = Decimal("100.0") - (weight_sum + ev.weight)

    return {
        "evaluation": {
            "id": ev.id,
            "title": ev.title,
            "type": ev.type,
            "date": ev.date,
            "weight": ev.weight,
            "is_published": ev.is_published,
            "is_locked": ev.is_locked,
            "avg_cache": ev.avg_cache,
        },
        "stats": {
            "count": stats.count,
            "min": stats.min,
            "max": stats.max,
            "avg": stats.avg,
            "by_status": stats.by_status,
        },
        "weights": {
            "other_sum": weight_sum,
            "remaining_after_this": remaining,
        },
        "period_closed": is_closed(ev.course_subject, ev.period),
    }


def course_subject_overview(*, course_subject_id: int, period_id: int) -> dict:
    """
    Foto general del curso–asignatura para el período: evaluaciones, pesos, bloqueo/publicación.
    """
    qs = evaluations_for(period=period_id, course_subject=course_subject_id)
    total_evals = qs.count()
    locked = qs.filter(is_locked=True).count()
    published = qs.filter(is_published=True).count()
    weight_sum = evaluations_weight_sum(period=period_id, course_subject=course_subject_id)

    return {
        "counts": {"total": total_evals, "locked": locked, "published": published},
        "weights": {"sum": weight_sum, "remaining": Decimal("100.0") - weight_sum},
        "is_closed": is_closed(course_subject_id, period_id),
        "items": list(evaluations_overview_for(course_subject_id, period_id)),
    }


def pending_students_for_evaluation(evaluation_id: int) -> List[int]:
    """
    Alumnos esperados para la evaluación que aún no tienen nota vigente.
    Requiere sistema de matrículas activo para roster; si no existe, retorna [].
    """
    ev = evaluation_by_id(evaluation_id)
    roster_ids = set(
        roster_student_ids_for_course_subject(
            course_subject=ev.course_subject,
            period=ev.period,
            active_only=True,
        )
    )
    if not roster_ids:
        return []

    graded_ids = set(
        EvaluationGrade.objects.filter(
            evaluation=ev, status=GradeStatus.VIGENTE
        ).values_list("student_id", flat=True)
    )
    return sorted(list(roster_ids - graded_ids))


def student_transcript_in_course_subject(
    *,
    student_id: int,
    course_subject_id: int,
    period_id: int,
    round_to: str = "0.1",
) -> TranscriptResult:
    """
    Retorna el desglose de notas (vigentes) y el promedio ponderado del estudiante en el curso–asignatura.
    - EXIMIDO: no computa en el promedio ponderado (se excluye de 'valid').
    - ANULADO: se ignora.
    """
    qs = evaluations_for(period=period_id, course_subject=course_subject_id).order_by("date", "title")
    items: List[WeightedItem] = []
    weight_sum = Decimal("0.0")
    weighted_total = Decimal("0.0")
    count_valid = 0

    for ev in qs:
        g = grade_by_eval_and_student(ev.id, student_id)
        grade_val: Optional[Decimal] = None
        if g and g.status == GradeStatus.VIGENTE:
            grade_val = g.grade
            weight_sum += ev.weight
            weighted_total += (ev.weight or Decimal("0.0")) * g.grade
            count_valid += 1
        items.append(
            WeightedItem(
                evaluation_id=ev.id,
                title=ev.title,
                weight=ev.weight,
                grade=grade_val,
            )
        )

    weighted_average: Optional[Decimal] = None
    if weight_sum > 0:
        weighted_average = (weighted_total / weight_sum).quantize(Decimal(round_to), rounding=ROUND_HALF_UP)

    return TranscriptResult(
        items=items,
        count_valid=count_valid,
        weight_sum=weight_sum,
        weighted_average=weighted_average,
    )


# =========================================================
# Consultas utilitarias
# =========================================================
def grades_distribution(evaluation_id: int) -> Dict[str, int]:
    """
    Distribución simple de notas (redondeadas a 0.1) en la evaluación.
    """
    from collections import Counter

    dist = Counter()
    for g in grades_for_evaluation(evaluation_id):
        if g.status != GradeStatus.VIGENTE:
            continue
        key = f"{g.grade.quantize(Decimal('0.1'))}"
        dist[key] += 1
    return dict(sorted(dist.items(), key=lambda kv: Decimal(kv[0])))


@transaction.atomic
def recompute_evaluation_average_cache(evaluation_id: int) -> None:
    """
    Recalcula y persiste el promedio de la evaluación en su campo cache.
    """
    ev = evaluation_by_id(evaluation_id)
    ev.recompute_average_cache()
