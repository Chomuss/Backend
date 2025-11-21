from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable, Optional

from django.db import transaction
from django.utils import timezone
from jsonschema import ValidationError

from academico.models import Course, AcademicPeriod, Student
from ..models.domain import (
    Enrollment,
    EnrollmentMovement,
    MovementType,
    WithdrawalReason,
)
from .validators import (
    ensure_course,
    ensure_student,
    ensure_withdrawal_reason,
    norm_date,
    validate_bulk_student_ids,
    validate_enroll_allowed,
    validate_end_allowed,
    validate_transfer_allowed,
)


# ======================================================
# Resultados tipados
# ======================================================
@dataclass
class CommandResult:
    ok: bool
    id: Optional[int] = None
    detail: str | None = None
    extra: dict | None = None


# ======================================================
# Operaciones unitarias
# ======================================================
@transaction.atomic
def enroll_student(*, student: int | Student, course: int | Course, start_date: date | str | None = None, actor=None, notes: str = "") -> CommandResult:
    std = ensure_student(student)
    crs = ensure_course(course)
    start = norm_date(start_date)

    # Validación de negocio
    validate_enroll_allowed(std, crs, start)

    enr = Enrollment.objects.create(
        student=std,
        course=crs,
        start_date=start,
        is_active=True,
        notes=notes or "",
    )

    EnrollmentMovement.objects.create(
        enrollment=enr,
        movement_type=MovementType.ENROLL,
        happened_at=timezone.now(),
        to_course=crs,
        actor=actor,
        notes=notes or "",
    )

    return CommandResult(ok=True, id=enr.id, detail="Estudiante matriculado.")


@transaction.atomic
def end_enrollment(*, enrollment: int | Enrollment, end_date: date | str | None = None, reason: int | str | WithdrawalReason | None = None, actor=None, notes: str = "") -> CommandResult:
    if not isinstance(enrollment, Enrollment):
        enr = Enrollment.objects.select_for_update().filter(id=int(enrollment)).first()
        if not enr:
            return CommandResult(ok=False, detail="Matrícula no encontrada.")
    else:
        enr = enrollment

    end = norm_date(end_date)
    validate_end_allowed(enr, end)
    wr = ensure_withdrawal_reason(reason) if reason else None

    enr.end_date = end
    enr.is_active = False
    enr.withdrawal_reason = wr
    enr.notes = notes or enr.notes
    enr.full_clean()
    enr.save(update_fields=["end_date", "is_active", "withdrawal_reason", "notes", "updated_at"])

    EnrollmentMovement.objects.create(
        enrollment=enr,
        movement_type=MovementType.END,
        happened_at=timezone.now(),
        from_course=enr.course,
        actor=actor,
        notes=notes or "",
    )

    return CommandResult(ok=True, id=enr.id, detail="Matrícula finalizada.")


@transaction.atomic
def transfer_enrollment(*, enrollment: int | Enrollment, to_course: int | Course, when: date | str | None = None, actor=None, notes: str = "") -> CommandResult:
    """
    Traslada la matrícula activa a otro curso:
      - Termina la matrícula actual en 'when'
      - Crea nueva matrícula activa desde 'when' en el curso destino
      - Registra movimientos TRANSFER_OUT y TRANSFER_IN
    """
    if not isinstance(enrollment, Enrollment):
        enr = Enrollment.objects.select_for_update().filter(id=int(enrollment)).first()
        if not enr:
            return CommandResult(ok=False, detail="Matrícula no encontrada.")
    else:
        enr = enrollment

    dest = ensure_course(to_course)
    w = norm_date(when)

    validate_transfer_allowed(enr, dest, w)

    validate_end_allowed(enr, w)
    enr.end_date = w
    enr.is_active = False
    enr.full_clean()
    enr.save(update_fields=["end_date", "is_active", "updated_at"])

    EnrollmentMovement.objects.create(
        enrollment=enr,
        movement_type=MovementType.TRANSFER_OUT,
        happened_at=timezone.now(),
        from_course=enr.course,
        to_course=dest,
        actor=actor,
        notes=notes or "",
    )

    new_enr = Enrollment.objects.create(
        student_id=enr.student_id,
        course=dest,
        start_date=w,
        is_active=True,
        notes=notes or "",
    )

    EnrollmentMovement.objects.create(
        enrollment=new_enr,
        movement_type=MovementType.TRANSFER_IN,
        happened_at=timezone.now(),
        from_course=enr.course,
        to_course=dest,
        actor=actor,
        notes=notes or "",
    )

    return CommandResult(ok=True, id=new_enr.id, detail="Traslado realizado.", extra={"from_enrollment_id": enr.id})


# ======================================================
# Operaciones masivas
# ======================================================
@transaction.atomic
def bulk_enroll(*, course: int | Course, student_ids: Iterable[int], start_date: date | str | None = None, actor=None, notes: str = "") -> dict:
    crs = ensure_course(course)
    start = norm_date(start_date)
    ids = validate_bulk_student_ids(student_ids)

    ok_ids: list[int] = []
    errors: list[dict] = []

    for sid in ids:
        try:
            std = ensure_student(sid)
            validate_enroll_allowed(std, crs, start)
            enr = Enrollment.objects.create(student=std, course=crs, start_date=start, is_active=True, notes=notes or "")
            EnrollmentMovement.objects.create(
                enrollment=enr,
                movement_type=MovementType.ENROLL,
                happened_at=timezone.now(),
                to_course=crs,
                actor=actor,
                notes=notes or "",
            )
            ok_ids.append(enr.id)
        except Exception as e:
            errors.append({"student_id": sid, "error": str(e)})

    return {"ok_ids": ok_ids, "errors": errors}


@transaction.atomic
def bulk_end_by_course(*, course: int | Course, end_date: date | str | None = None, reason: int | str | WithdrawalReason | None = None, actor=None, notes: str = "") -> dict:
    crs = ensure_course(course)
    end = norm_date(end_date)
    wr = ensure_withdrawal_reason(reason) if reason else None

    qs = Enrollment.objects.select_for_update().filter(course=crs, is_active=True).order_by("id")
    ok_ids: list[int] = []
    errors: list[dict] = []

    for enr in qs:
        try:
            validate_end_allowed(enr, end)
            enr.end_date = end
            enr.is_active = False
            enr.withdrawal_reason = wr
            enr.notes = notes or enr.notes
            enr.full_clean()
            enr.save(update_fields=["end_date", "is_active", "withdrawal_reason", "notes", "updated_at"])
            EnrollmentMovement.objects.create(
                enrollment=enr,
                movement_type=MovementType.END,
                happened_at=timezone.now(),
                from_course=crs,
                actor=actor,
                notes=notes or "",
            )
            ok_ids.append(enr.id)
        except Exception as e:
            errors.append({"enrollment_id": enr.id, "error": str(e)})

    return {"ok_ids": ok_ids, "errors": errors}


@transaction.atomic
def close_period_enrollments(*, period: int | AcademicPeriod, end_date: date | str | None = None, reason: int | str | WithdrawalReason | None = None, actor=None, notes: str = "") -> dict:
    """
    Cierra TODAS las matrículas activas cuyo curso pertenece al periodo indicado.
    Si end_date no se especifica, usa la fecha de fin del período.
    """
    if not isinstance(period, AcademicPeriod):
        from academico.models import AcademicPeriod as AP 
        try:
            period = AP.objects.get(pk=int(period))
        except Exception:
            raise ValidationError("Período no encontrado.")

    end = norm_date(end_date or period.end_date)
    wr = ensure_withdrawal_reason(reason) if reason else None

    qs = Enrollment.objects.select_for_update().filter(course__period=period, is_active=True).order_by("id")
    ok_ids: list[int] = []
    errors: list[dict] = []

    for enr in qs:
        try:
            validate_end_allowed(enr, end)
            enr.end_date = end
            enr.is_active = False
            enr.withdrawal_reason = wr
            enr.notes = notes or enr.notes
            enr.full_clean()
            enr.save(update_fields=["end_date", "is_active", "withdrawal_reason", "notes", "updated_at"])
            EnrollmentMovement.objects.create(
                enrollment=enr,
                movement_type=MovementType.END,
                happened_at=timezone.now(),
                from_course=enr.course,
                actor=actor,
                notes=notes or "",
            )
            ok_ids.append(enr.id)
        except Exception as e:
            errors.append({"enrollment_id": enr.id, "error": str(e)})

    return {"ok_ids": ok_ids, "errors": errors}
