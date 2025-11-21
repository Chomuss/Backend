from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time
from typing import Optional

from django.db import transaction
from django.db.models import Count

from rest_framework.exceptions import ValidationError

from ..models.domain import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceService,
    AttendanceSession,
    AttendanceStatus,
    JustificationCategory,
    JustificationStatus,
)
from . import validators as V


@dataclass
class CommandResult:
    ok: bool
    id: Optional[int] = None
    detail: str = ""
    extra: dict = field(default_factory=dict)


# ======================================================
# Utilidades internas
# ======================================================
def _recalc_summary_for(student_id: int, cs_id: int, period_id: int):
    """
    Recalcula el resumen (denormalizado) para un estudiante en un CourseSubject de un período.
    """
    from ..models.domain import AttendanceSummary
    recs = (
        AttendanceRecord.objects.filter(
            student_id=student_id,
            session__course_subject_id=cs_id,
            session__period_id=period_id,
        )
        .values("status")
        .annotate(n=Count("id"))
    )
    base = {k: 0 for k in AttendanceStatus.values}
    total = 0
    for row in recs:
        base[row["status"]] = row["n"]
        total += row["n"]

    obj, _ = AttendanceSummary.objects.get_or_create(
        student_id=student_id,
        course_subject_id=cs_id,
        period_id=period_id,
    )
    obj.total = total
    obj.presentes = base.get(AttendanceStatus.PRESENTE, 0)
    obj.ausentes = base.get(AttendanceStatus.AUSENTE, 0)
    obj.justificadas = base.get(AttendanceStatus.JUSTIFICADA, 0)
    obj.atrasos = base.get(AttendanceStatus.ATRASO, 0)
    obj.save()


def _maybe_recalc_for_session(session: AttendanceSession):
    stu_ids = list(
        AttendanceRecord.objects.filter(session=session).values_list("student_id", flat=True)
    )
    if not stu_ids:
        return
    for sid in stu_ids:
        _recalc_summary_for(sid, session.course_subject_id, session.period_id)


# ======================================================
# Abrir sesión
# ======================================================
@transaction.atomic
def open_session(
    *,
    period_id: int,
    course_subject_id: int,
    day: date,
    block_code: str | None = None,
    start_time: time | None = None,
    end_time: time | None = None,
    planned_students: int = 0,
    taken_by=None,
    notes: str = "",
) -> CommandResult:
    V.validate_block_or_time(block_code=block_code, start_time=start_time, end_time=end_time)

    cs = AttendanceSession._meta.get_field("course_subject").remote_field.model.objects.filter(id=course_subject_id).select_related("course", "course__period").first()
    if not cs:
        return CommandResult(False, detail="Curso–Asignatura no encontrado.")
    if cs.course.period_id != period_id:
        return CommandResult(False, detail="El período no coincide con el del Curso–Asignatura.")

    period = cs.course.period
    V.validate_session_date_within_period(session_date=day, period=period)

    V.validate_session_duplicate(
        course_subject_id=course_subject_id,
        session_date=day,
        block_code=block_code,
        start_time=start_time,
        end_time=end_time,
    )

    obj = AttendanceSession.objects.create(
        period_id=period_id,
        course_subject_id=course_subject_id,
        date=day,
        block_code=(block_code or "").strip(),
        start_time=start_time,
        end_time=end_time,
        planned_students=max(0, planned_students or 0),
        taken_by=taken_by,
        notes=notes or "",
    )
    return CommandResult(True, id=obj.id, detail="Sesión creada.")


# ======================================================
# Registrar asistencia
# ======================================================
@transaction.atomic
def register_attendance(
    *,
    session_id: int,
    entries: list[dict],
    actor=None,
    enforce_membership: bool = True,
) -> CommandResult:
    session = AttendanceSession.objects.select_related("course_subject", "period").get(pk=session_id)

    V.validate_session_not_closed(session)
    if actor:
        V.validate_teacher_permission(actor, session)

    created, updated, errors = 0, 0, []

    for idx, e in enumerate(entries):
        try:
            student_id = int(e["student_id"])
            status = (e.get("status") or "").upper()
            minutes_late = int(e.get("minutes_late") or 0)
            justification_id = e.get("justification_id")
            notes = e.get("notes") or ""

            V.validate_valid_status(status)
            V.validate_minutes_for_status(status, minutes_late)

            just = None
            if justification_id:
                just = AttendanceJustification.objects.filter(id=justification_id).first()
                if not just:
                    raise ValidationError("Justificación no encontrada.")
            V.validate_justification_applicable(status, just)

            if enforce_membership:
                V.validate_student_belongs_to_course_subject(student_id, session.course_subject)

            rec, was_created = AttendanceRecord.objects.get_or_create(
                session=session, student_id=student_id, defaults={}
            )
            rec.status = status
            rec.minutes_late = minutes_late
            rec.justification = just
            rec.notes = notes[:240]
            rec.full_clean()
            rec.save()
            created += 1 if was_created else 0
            updated += 0 if was_created else 1

        except ValidationError as ex:
            errors.append({"index": idx, "detail": str(ex.detail if hasattr(ex, "detail") else ex)})
        except Exception as ex:
            errors.append({"index": idx, "detail": str(ex)})

    _maybe_recalc_for_session(session)

    detail = f"Procesados: {created + updated}. Creados: {created}. Actualizados: {updated}."
    return CommandResult(True, id=session.id, detail=detail, extra={"errors": errors} if errors else {})


# ======================================================
# Justificar
# ======================================================
@transaction.atomic
def create_justification(
    *,
    student_id: int,
    day: date,
    session_id: int | None = None,
    category: str = JustificationCategory.OTRO,
    reason: str = "",
    evidence=None,
    submitted_by=None,
) -> CommandResult:
    if session_id:
        s = AttendanceSession.objects.filter(id=session_id).first()
        if not s:
            return CommandResult(False, detail="Sesión no encontrada.")
        if s.date != day:
            return CommandResult(False, detail="Fecha no coincide con la sesión indicada.")

    j = AttendanceJustification.objects.create(
        student_id=student_id,
        session_id=session_id,
        date=day,
        category=category,
        reason=reason[:2000],
        evidence=evidence,
        submitted_by=submitted_by,
        status=JustificationStatus.PENDIENTE,
    )
    return CommandResult(True, id=j.id, detail="Justificación creada (pendiente).")


@transaction.atomic
def decide_justification(
    *,
    justification_id: int,
    decision: str,
    by_user,
    notes: str = "",
) -> CommandResult:
    j = AttendanceJustification.objects.select_related("session").filter(id=justification_id).first()
    if not j:
        return CommandResult(False, detail="Justificación no encontrada.")

    if decision == "approve":
        j.approve(by_user, notes)
    elif decision == "reject":
        j.reject(by_user, notes)
    elif decision == "annul":
        j.annul(by_user, notes)
    else:
        return CommandResult(False, detail="Decisión inválida.")

    if j.status == JustificationStatus.APROBADA:
        rec = AttendanceRecord.objects.filter(
            student_id=j.student_id,
            session__date=j.date,
            session__course_subject=(j.session.course_subject if j.session_id else None)
        )
        if j.session_id:
            rec = rec.filter(session=j.session_id)
        rec = rec.first()
        if rec:
            rec.status = AttendanceStatus.JUSTIFICADA
            rec.justification = j
            rec.full_clean()
            rec.save()
            _recalc_summary_for(rec.student_id, rec.session.course_subject_id, rec.session.period_id)

    return CommandResult(True, id=j.id, detail=f"Justificación {j.get_status_display()}.")


# ======================================================
# Cerrar sesión
# ======================================================
@transaction.atomic
def close_session(*, session_id: int, actor=None) -> CommandResult:
    s = AttendanceSession.objects.select_related("course_subject", "period").get(pk=session_id)
    V.validate_session_not_closed(s)
    if actor:
        V.validate_teacher_permission(actor, s)

    AttendanceService.close_session(s, actor)
    _maybe_recalc_for_session(s)
    return CommandResult(True, id=s.id, detail="Sesión cerrada.")


# ======================================================
# Operaciones en lote
# ======================================================
@transaction.atomic
def bulk_open_sessions(
    *,
    period_id: int,
    course_subject_ids: list[int],
    day: date,
    block_code: str | None = None,
    start_time: time | None = None,
    end_time: time | None = None,
    planned_students: int = 0,
    taken_by=None,
    notes: str = "",
) -> dict:
    ok_ids: list[int] = []
    errors: list[dict] = []
    for cs_id in course_subject_ids:
        res = open_session(
            period_id=period_id,
            course_subject_id=cs_id,
            day=day,
            block_code=block_code,
            start_time=start_time,
            end_time=end_time,
            planned_students=planned_students,
            taken_by=taken_by,
            notes=notes,
        )
        if res.ok:
            ok_ids.append(res.id)
        else:
            errors.append({"course_subject_id": cs_id, "detail": res.detail})
    return {"ok_ids": ok_ids, "errors": errors}


@transaction.atomic
def bulk_register_attendance(
    *,
    session_id: int,
    entries: list[dict],
    actor=None,
    enforce_membership: bool = True,
) -> dict:
    res = register_attendance(
        session_id=session_id,
        entries=entries,
        actor=actor,
        enforce_membership=enforce_membership,
    )
    status_code = 207 if res.extra.get("errors") else 200
    return {"ok": res.ok, "session_id": res.id, "detail": res.detail, "errors": res.extra.get("errors", []), "status": status_code}
