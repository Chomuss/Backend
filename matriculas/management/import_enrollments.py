from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from typing import IO, Any, Iterable

from django.db import transaction
from django.utils.timezone import localdate

from academico.services.queries import course_by_natural_key
from academico.models import Student
from ..services import commands as cmd
from ..services.validators import parse_date

log = logging.getLogger(__name__)

from usuarios.models.domain import User





@dataclass
class ImportRow:
    action: str
    student_id: int | None
    student_rut: str | None
    course_id: int | None
    course_nk: str | None
    to_course_id: int | None
    to_course_nk: str | None
    start_date: str | None
    end_date: str | None
    notes: str | None


def _open_csv(csv_path_or_fh: str | IO[str]) -> Iterable[dict[str, str]]:
    if hasattr(csv_path_or_fh, "read"):
        return csv.DictReader(csv_path_or_fh)
    f = open(csv_path_or_fh, newline="", encoding="utf-8")
    return csv.DictReader(f)


def _resolve_student(student_id: int | None, student_rut: str | None) -> Student | None:
    if student_id:
        return Student.objects.filter(id=student_id).first()
    if student_rut:
        return Student.objects.filter(rut__iexact=student_rut.strip()).first()
    return None


def _resolve_course(course_id: int | None, course_nk: str | None):
    if course_id:
        from academico.models import Course
        return Course.objects.filter(id=course_id).first()
    if course_nk:
        try:
            period_key, grade_str, section = course_nk.split("|")
            grade = int(grade_str)
            return course_by_natural_key(period=period_key, grade=grade, section=section)
        except Exception:
            return None
    return None

 
def process_enrollments_csv(csv_path_or_fh: str | IO[str], *, dry_run: bool = True, actor: User | None = None) -> dict[str, Any]:
    """
    Formato esperado (cabeceras flexibles, case-insensitive):
      action (ENROLL|END|TRANSFER)
      student_id | student_rut
      course_id | course_nk
      to_course_id | to_course_nk  (solo TRANSFER)
      start_date (YYYY-MM-DD)      (ENROLL/TRANSFER)
      end_date (YYYY-MM-DD)        (END/TRANSFER)
      notes (opcional)

    Reglas:
      - ENROLL  => crea matrícula activa (si no existe otra activa)
      - END     => finaliza matrícula activa en el curso indicado
      - TRANSFER=> cierra la activa en curso origen y abre en curso destino el mismo día
    """
    rows = _open_csv(csv_path_or_fh)
    total = created = ended = transferred = 0
    errors: list[dict[str, Any]] = []

    @transaction.atomic
    def _apply(rownum: int, item: ImportRow):
        nonlocal created, ended, transferred

        s = _resolve_student(item.student_id, item.student_rut)
        if not s:
            raise ValueError("Estudiante no encontrado (por id o rut).")

        action = (item.action or "").strip().upper()
        if action not in {"ENROLL", "END", "TRANSFER"}:
            raise ValueError("Acción inválida. Use ENROLL, END o TRANSFER.")

        if action == "ENROLL":
            course = _resolve_course(item.course_id, item.course_nk)
            if not course:
                raise ValueError("Course no encontrado (id o course_nk).")
            sd = parse_date(item.start_date) or localdate()
            res = cmd.create_enrollment(student=s.id, course=course.id, start_date=sd, actor=actor, notes=item.notes or "")
            if not res.ok:
                raise ValueError(res.detail or "No se pudo crear la matrícula.")
            created += 1
            return

        if action == "END":
            course = _resolve_course(item.course_id, item.course_nk)
            if not course:
                raise ValueError("Course no encontrado (id o course_nk).")
            ed = parse_date(item.end_date) or localdate()
            enr = s.enrollments.filter(is_active=True, course=course).first()
            if not enr:
                raise ValueError("No hay matrícula activa del estudiante en ese curso.")
            res = cmd.end_enrollment(enrollment=enr.id, end_date=ed, reason=None, actor=actor, notes=item.notes or "")
            if not res.ok:
                raise ValueError(res.detail or "No se pudo finalizar la matrícula.")
            ended += 1
            return

        if action == "TRANSFER":
            from_course = _resolve_course(item.course_id, item.course_nk)
            to_course = _resolve_course(item.to_course_id, item.to_course_nk)
            if not from_course or not to_course:
                raise ValueError("Course origen/destino no encontrado.")
            move_date = parse_date(item.end_date) or parse_date(item.start_date) or localdate()
            res = cmd.transfer_enrollment(student=s.id, from_course=from_course.id, to_course=to_course.id, date=move_date, actor=actor, notes=item.notes or "")
            if not res.ok:
                raise ValueError(res.detail or "No se pudo transferir la matrícula.")
            transferred += 1
            return

    for idx, raw in enumerate(rows, start=2):
        total += 1
        row = {k.lower().strip(): (v.strip() if isinstance(v, str) else v) for k, v in (raw or {}).items()}
        item = ImportRow(
            action=row.get("action"),
            student_id=int(row["student_id"]) if row.get("student_id") else None,
            student_rut=row.get("student_rut"),
            course_id=int(row["course_id"]) if row.get("course_id") else None,
            course_nk=row.get("course_nk"),
            to_course_id=int(row["to_course_id"]) if row.get("to_course_id") else None,
            to_course_nk=row.get("to_course_nk"),
            start_date=row.get("start_date"),
            end_date=row.get("end_date"),
            notes=row.get("notes"),
        )
        try:
            if dry_run:
                with transaction.atomic():
                    _apply(idx, item)
                    raise transaction.TransactionManagementError("DRY-RUN")
            else:
                _apply(idx, item)
        except transaction.TransactionManagementError:
            pass
        except Exception as ex:
            log.warning("Import row error (line %s): %s", idx, ex)
            errors.append({"line": idx, "error": str(ex), "row": raw})

    return {
        "ok": len(errors) == 0,
        "total": total,
        "created": created,
        "ended": ended,
        "transferred": transferred,
        "errors": errors,
        "dry_run": dry_run,
    }
