from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional

from django.db import transaction

from ..models.domain import Evaluation, EvaluationGrade, GradeStatus, PeriodClosure
from ..policies import (
    can_close_period_for_course_subject,
    can_edit_evaluation,
    can_manage_grade,
    ensure_authenticated,
)
from ..selectors import evaluation_by_id
from .validators import (
    WeightCheck,
    ensure_actor_can_manage_course_subject,
    ensure_closure_can_toggle,
    ensure_date_in_period,
    ensure_date_reasonable,
    ensure_period_not_closed,
    ensure_publishable,
    ensure_same_period,
    ensure_unlocked,
    ensure_grade_editable,
    validate_grade_value,
    validate_unique_title,
    validate_weight_within_limit,
)


# =========================================================
# Result helpers
# =========================================================
@dataclass(frozen=True)
class CommandResult:
    ok: bool
    detail: str = ""
    id: Optional[int] = None
    extra: Dict[str, Any] = field(default_factory=dict)


def _ok(detail: str = "", id: Optional[int] = None, **extra) -> CommandResult:
    return CommandResult(ok=True, detail=detail, id=id, extra=extra)


def _err(detail: str) -> CommandResult:
    return CommandResult(ok=False, detail=detail)


# =========================================================
# Evaluations
# =========================================================
@transaction.atomic
def create_evaluation(
    *,
    course_subject,
    period,
    title: str,
    type: str,
    date,
    weight: Decimal,
    notes: str = "",
    attachment=None,
    actor,
) -> CommandResult:
    ensure_authenticated(actor)
    ensure_actor_can_manage_course_subject(actor, course_subject)
    ensure_same_period(course_subject, period)
    ensure_period_not_closed(course_subject, period)
    ensure_date_in_period(date, period)
    ensure_date_reasonable(date, period)
    validate_unique_title(course_subject, period, title)
    wc: WeightCheck = validate_weight_within_limit(
        course_subject=course_subject, period=period, new_weight=weight
    )

    ev = Evaluation.objects.create(
        course_subject=course_subject,
        period=period,
        title=title,
        type=type,
        date=date,
        weight=weight,
        notes=notes or "",
        attachment=attachment,
    )
    return _ok(
        f"Evaluación creada. Ponderaciones restantes: {wc.remaining}%.",
        id=ev.id,
        weights={"current_sum": wc.current_sum, "new_sum": wc.new_sum, "remaining": wc.remaining},
    )


@transaction.atomic
def update_evaluation(
    *,
    evaluation_id: int,
    changes: Dict[str, Any],
    actor,
) -> CommandResult:
    ev = evaluation_by_id(evaluation_id)
    ensure_authenticated(actor)
    if not can_edit_evaluation(actor, ev):
        return _err("No autorizado para editar esta evaluación.")
    ensure_unlocked(ev)
    ensure_period_not_closed(ev.course_subject, ev.period)

    new_title = changes.get("title", ev.title)
    new_period = changes.get("period", ev.period)
    new_cs = changes.get("course_subject", ev.course_subject)
    new_date = changes.get("date", ev.date)
    new_weight = changes.get("weight", ev.weight)

    ensure_same_period(new_cs, new_period)
    ensure_date_in_period(new_date, new_period)
    ensure_date_reasonable(new_date, new_period)
    validate_unique_title(new_cs, new_period, new_title, exclude_evaluation=ev.id)
    wc: WeightCheck = validate_weight_within_limit(
        course_subject=new_cs, period=new_period, new_weight=new_weight, exclude_evaluation=ev.id
    )

    for f, v in changes.items():
        setattr(ev, f, v)
    ev.full_clean()
    ev.save()

    return _ok(
        "Evaluación actualizada.",
        id=ev.id,
        weights={"current_sum": wc.current_sum, "new_sum": wc.new_sum, "remaining": wc.remaining},
    )


@transaction.atomic
def set_publish(
    *, evaluation_id: int, publish: bool, actor
) -> CommandResult:
    ev = evaluation_by_id(evaluation_id)
    ensure_authenticated(actor)
    if not can_edit_evaluation(actor, ev):
        return _err("No autorizado para publicar/despublicar.")
    if publish:
        ensure_publishable(ev)
        ev.publish()
        return _ok("Evaluación publicada.", id=ev.id)
    else:
        ev.unpublish()
        return _ok("Evaluación despublicada.", id=ev.id)


@transaction.atomic
def set_lock(
    *, evaluation_id: int, lock: bool, actor
) -> CommandResult:
    ev = evaluation_by_id(evaluation_id)
    ensure_authenticated(actor)
    if not can_edit_evaluation(actor, ev):
        return _err("No autorizado para bloquear/desbloquear.")

    if lock:
        ensure_period_not_closed(ev.course_subject, ev.period)
        ev.lock()
        return _ok("Evaluación bloqueada.", id=ev.id)
    else:
        ev.unlock() 
        return _ok("Evaluación desbloqueada.", id=ev.id)


# =========================================================
# Grades
# =========================================================
@transaction.atomic
def upsert_grade(
    *,
    evaluation_id: int,
    student_id: int,
    grade: Decimal,
    status: str = GradeStatus.VIGENTE,
    comment: str = "",
    actor,
) -> CommandResult:
    ev = evaluation_by_id(evaluation_id)
    ensure_authenticated(actor)
    if not can_manage_grade(actor, ev):
        return _err("No autorizado para gestionar notas en esta evaluación.")
    validate_grade_value(grade)

    obj, _created = EvaluationGrade.objects.get_or_create(
        evaluation=ev, student_id=student_id, defaults={"grade": grade, "status": status, "comment": comment}
    )
    obj.grade = grade
    obj.status = status
    obj.comment = comment or ""
    ensure_grade_editable(obj)
    obj.full_clean()
    obj.save()

    ev.recompute_average_cache()
    return _ok("Nota registrada/actualizada.", id=obj.id)


@transaction.atomic
def bulk_upsert_grades(
    *,
    evaluation_id: int,
    entries: List[dict],
    actor,
) -> Dict[str, Any]:
    """
    entries: [{student, grade, status?, comment?}, ...]
    """
    ev = evaluation_by_id(evaluation_id)
    ensure_authenticated(actor)
    if not can_manage_grade(actor, ev):
        return {"errors": [{"detail": "No autorizado."}], "ok_ids": []}

    ok_ids: List[int] = []
    errors: List[dict] = []

    for idx, e in enumerate(entries):
        try:
            g = Decimal(str(e["grade"]))
            st = e.get("status", GradeStatus.VIGENTE)
            cm = e.get("comment", "")
            res = upsert_grade(
                evaluation_id=evaluation_id,
                student_id=int(e["student"]),
                grade=g,
                status=st,
                comment=cm,
                actor=actor,
            )
            if res.ok and res.id:
                ok_ids.append(res.id)
            else:
                errors.append({"index": idx, "detail": res.detail})
        except Exception as ex:
            errors.append({"index": idx, "detail": str(ex)})

    ev.recompute_average_cache()
    return {"ok_ids": ok_ids, "errors": errors}


# =========================================================
# Period Closure
# =========================================================
@transaction.atomic
def close_period(
    *,
    course_subject,
    period,
    notes: str = "",
    actor,
) -> CommandResult:
    ensure_authenticated(actor)
    if not can_close_period_for_course_subject(actor, course_subject):
        return _err("No autorizado para cerrar período en este curso–asignatura.")

    obj, _ = PeriodClosure.objects.get_or_create(course_subject=course_subject, period=period)
    ensure_closure_can_toggle(obj, closing=True)
    obj.close(by_user=actor, notes=notes or "")
    return _ok("Período cerrado.", id=obj.id, exact_100=obj.weights_exact_100, sum=obj.weights_sum_snapshot)


@transaction.atomic
def reopen_period(
    *,
    course_subject,
    period,
    notes: str = "",
    actor,
) -> CommandResult:
    ensure_authenticated(actor)
    if not can_close_period_for_course_subject(actor, course_subject):
        return _err("No autorizado para reabrir período en este curso–asignatura.")

    obj, _ = PeriodClosure.objects.get_or_create(course_subject=course_subject, period=period)
    ensure_closure_can_toggle(obj, closing=False)
    obj.reopen(by_user=actor, notes=notes or "")
    return _ok("Período reabierto.", id=obj.id)
