from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.utils import timezone

from ..models.domain import (
    Evaluation,
    EvaluationGrade,
    PeriodClosure,
)

# =========================================================
# Helpers / Tipos
# =========================================================
@dataclass(frozen=True)
class WeightCheck:
    current_sum: Decimal
    new_sum: Decimal
    remaining: Decimal 


def _id(obj_or_id):
    return getattr(obj_or_id, "id", obj_or_id)


# =========================================================
# Validaciones de Evaluations
# =========================================================
def ensure_same_period(course_subject, period) -> None:
    """
    Garantiza que el período coincida con el del Curso–Asignatura.
    """
    cs = course_subject
    if _id(period) != cs.course.period_id:
        raise ValidationError("El período no coincide con el del Curso–Asignatura.")


def ensure_date_in_period(date, period) -> None:
    """
    Valida que la 'date' esté dentro del rango del período.
    """
    if not (period.start_date <= date <= period.end_date):
        raise ValidationError("La fecha debe estar dentro del período académico.")


def ensure_date_reasonable(date, period, max_days: int = 365) -> None:
    """
    Evita fechas desfasadas mucho después del inicio del período (sanity check).
    """
    if (date - period.start_date).days > max_days:
        raise ValidationError(
            f"La fecha excede el límite razonable de {max_days} días desde el inicio del período."
        )


def ensure_period_not_closed(course_subject, period) -> None:
    """
    Impide operaciones si el período está cerrado para ese curso–asignatura.
    """
    if PeriodClosure.objects.filter(
        course_subject=course_subject, period=period, is_closed=True
    ).exists():
        raise ValidationError(
            "El período está cerrado para este Curso–Asignatura; operación no permitida."
        )


def validate_unique_title(course_subject, period, title: str, exclude_evaluation: Optional[int] = None) -> None:
    """
    Evita títulos duplicados por curso–asignatura y período.
    """
    qs = Evaluation.objects.filter(course_subject=course_subject, period=period, title=title)
    if exclude_evaluation:
        qs = qs.exclude(pk=exclude_evaluation)
    if qs.exists():
        raise ValidationError("Ya existe una evaluación con ese título en el mismo curso y período.")


def validate_weight_within_limit(
    *,
    course_subject,
    period,
    new_weight: Decimal,
    exclude_evaluation: Optional[int] = None,
) -> WeightCheck:
    """
    Asegura que la suma de ponderaciones no supere 100%.
    Retorna metadatos útiles para UI (sumas/remaining).
    """
    agg = (
        Evaluation.objects.filter(course_subject=course_subject, period=period)
        .exclude(pk=exclude_evaluation)
        .aggregate(s=models.Sum("weight"))
    )
    current_sum = agg["s"] or Decimal("0.0")
    new_sum = current_sum + (new_weight or Decimal("0.0"))
    if new_sum > Decimal("100.0"):
        raise ValidationError(
            f"La suma de ponderaciones excede el 100% (actual con la nueva: {new_sum}%)."
        )
    remaining = Decimal("100.0") - new_sum
    return WeightCheck(current_sum=current_sum, new_sum=new_sum, remaining=remaining)


def ensure_unlocked(evaluation: Evaluation) -> None:
    """
    Impide cambios si la evaluación está bloqueada.
    """
    if evaluation.is_locked:
        raise ValidationError("La evaluación está bloqueada; no se puede modificar.")


def ensure_publishable(evaluation: Evaluation) -> None:
    """
    Reglas mínimas para publicar: fecha válida, peso válido, sumatoria ≤100, período abierto.
    """
    ensure_period_not_closed(evaluation.course_subject, evaluation.period)
    ensure_date_in_period(evaluation.date, evaluation.period)
    validate_weight_within_limit(
        course_subject=evaluation.course_subject,
        period=evaluation.period,
        new_weight=evaluation.weight,
        exclude_evaluation=evaluation.id,
    )


# =========================================================
# Validaciones de Grades
# =========================================================
def ensure_grade_editable(grade: EvaluationGrade) -> None:
    """
    Evita cambios si la evaluación se encuentra bloqueada o el período está cerrado.
    """
    ev = grade.evaluation
    if ev.is_locked:
        raise ValidationError("La evaluación está bloqueada; no se pueden modificar notas.")
    ensure_period_not_closed(ev.course_subject, ev.period)


def validate_grade_value(value: Decimal) -> None:
    """
    Valida el rango de nota 1.0–7.0 (decimales de 0.1 típicos; no se fuerza stepping).
    """
    if value is None:
        raise ValidationError("Debe indicar un valor de nota.")
    if value < Decimal("1.0") or value > Decimal("7.0"):
        raise ValidationError("La nota debe estar entre 1.0 y 7.0.")


# =========================================================
# Validación de permisos
# =========================================================
def ensure_actor_can_manage_course_subject(actor, course_subject) -> None:
    """
    Reglas simples de autorización: staff puede todo;
    si no es staff, debe ser docente del course_subject.
    (Puedes reemplazar por tu sistema central de policies.)
    """
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("Debe autenticarse.")
    if getattr(actor, "is_staff", False) or getattr(actor, "is_superuser", False):
        return

    if hasattr(course_subject, "teacher_id") and course_subject.teacher_id == actor.id:
        return

    try:
        from academico.models.domain import TeacherAssignment
        if TeacherAssignment.objects.filter(
            teacher=actor, course_subject=course_subject
        ).exists():
            return
    except Exception:
        pass

    raise PermissionDenied("No tiene permiso para gestionar este Curso–Asignatura.")


# =========================================================
# Utils de cierre de período
# =========================================================
def ensure_closure_can_toggle(closure: PeriodClosure, closing: bool) -> None:
    """
    Valida condiciones mínimas para cerrar/reabrir:
    - Cerrar: sumatoria ≤ 100 (se valida en PeriodClosure.close()).
    - Reabrir: permitido siempre, pero puedes agregar reglas.
    """
    if closing and closure.is_closed:
        raise ValidationError("El período ya está cerrado.")
    if (not closing) and (not closure.is_closed):
        raise ValidationError("El período ya está abierto.")


def stamp_now_if(closing: bool) -> dict:
    """
    Devuelve campos de timestamp útiles para close/reopen.
    """
    if closing:
        return {"closed_at": timezone.now()}
    return {"closed_at": None}
