from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Iterable, Optional, Any

from django.core.exceptions import ValidationError
from django.utils import timezone

from academico.models import Course, AcademicPeriod, Student
from ..models.domain import Enrollment, WithdrawalReason

from django.utils.dateparse import parse_date as dj_parse_date, parse_datetime as dj_parse_datetime


__all__ = ["parse_date"]


def _excel_serial_to_date(n: float) -> date:
    """
    Convierte números de serie de Excel a fecha.
    Excel usa base 1899-12-30 (por el bug del año 1900).
    """
    base = datetime(1899, 12, 30)
    return (base + timedelta(days=float(n))).date()


def parse_date(value: Any) -> Optional[date]:
    """
    Devuelve una date (o None) a partir de múltiples formatos:
      - date/datetime ya nativos
      - ISO (YYYY-MM-DD), y datetimes ISO/Zulu
      - Formatos comunes: DD/MM/YYYY, DD-MM-YYYY, YYYY/MM/DD, YYYY.MM.DD, DD.MM.YYYY
      - Número de serie Excel (int/float)
      - Epoch segundos (int/float) como último intento

    Lanza ValueError si no puede parsear.
    """
    if value is None or value == "":
        return None

    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        dt = timezone.localtime(value) if timezone.is_aware(value) else value
        return dt.date()

    if isinstance(value, (int, float)):
        try:
            return _excel_serial_to_date(float(value))
        except Exception:
            pass
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc).date()
        except Exception:
            pass

    s = str(value).strip()
    if not s:
        return None

    # ISO solo fecha
    d = dj_parse_date(s)
    if d:
        return d

    # ISO datetime
    dt = dj_parse_datetime(s)
    if dt:
        if timezone.is_aware(dt):
            dt = timezone.localtime(dt)
        return dt.date()

    # Formatos comunes
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%Y.%m.%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue

    raise ValueError(f"Fecha inválida: {value!r}")

# ======================================================
# Helpers de fechas / normalización
# ======================================================
def norm_date(value) -> date:
    """
    Acepta date | datetime | str(YYYY-MM-DD) y retorna date.
    Lanza ValidationError si el formato es inválido.
    """
    if value is None:
        return timezone.localdate()
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value).date()
        except Exception:
            raise ValidationError("Fecha inválida. Use formato 'YYYY-MM-DD'.")
    raise ValidationError("Tipo de fecha no soportado.")


# ======================================================
# Normalización de entrada / existencia
# ======================================================
def ensure_student(student_or_id) -> Student:
    if isinstance(student_or_id, Student):
        return student_or_id
    try:
        return Student.objects.get(pk=int(student_or_id))
    except Exception:
        raise ValidationError("Estudiante no encontrado.")


def ensure_course(course_or_id) -> Course:
    if isinstance(course_or_id, Course):
        return course_or_id
    try:
        return Course.objects.select_related("period").get(pk=int(course_or_id))
    except Exception:
        raise ValidationError("Curso no encontrado.")


def ensure_withdrawal_reason(reason_or_id_or_code: Optional[str | int | WithdrawalReason]) -> Optional[WithdrawalReason]:
    if not reason_or_id_or_code:
        return None
    if isinstance(reason_or_id_or_code, WithdrawalReason):
        return reason_or_id_or_code
    # por id
    if isinstance(reason_or_id_or_code, int) or (isinstance(reason_or_id_or_code, str) and str(reason_or_id_or_code).isdigit()):
        try:
            return WithdrawalReason.objects.get(pk=int(reason_or_id_or_code))
        except WithdrawalReason.DoesNotExist:
            raise ValidationError("Causal de retiro no encontrada (id).")
    # por código
    try:
        return WithdrawalReason.objects.get(code=str(reason_or_id_or_code))
    except WithdrawalReason.DoesNotExist:
        raise ValidationError("Causal de retiro no encontrada (código).")


# ======================================================
# Validaciones de negocio
# ======================================================
@dataclass(frozen=True)
class EnrollContext:
    student: Student
    course: Course
    start_date: date


def validate_enroll_allowed(student: Student, course: Course, start_date: date) -> EnrollContext:
    """
    Reglas:
      - curso activo y su período activo
      - estudiante sin matrícula activa
      - no duplicar misma matrícula exacta por (student, course, start_date)
    """
    if not course.is_active:
        raise ValidationError("El curso está inactivo.")
    period: AcademicPeriod | None = getattr(course, "period", None)
    if not period or not period.is_active:
        raise ValidationError("El período del curso no está activo.")

    if Enrollment.objects.filter(student=student, is_active=True).exists():
        raise ValidationError("El estudiante ya posee una matrícula activa.")

    if Enrollment.objects.filter(student=student, course=course, start_date=start_date).exists():
        raise ValidationError("Ya existe una matrícula con esa fecha de inicio para el curso.")

    return EnrollContext(student=student, course=course, start_date=start_date)


def validate_end_allowed(enrollment: Enrollment, end_date: date):
    if not enrollment.is_active:
        raise ValidationError("La matrícula ya está finalizada.")
    if end_date < enrollment.start_date:
        raise ValidationError("La fecha de fin no puede ser anterior al inicio.")


def validate_transfer_allowed(enrollment: Enrollment, to_course: Course, when_date: date):
    if not enrollment.is_active:
        raise ValidationError("La matrícula origen no está activa.")
    if when_date < enrollment.start_date:
        raise ValidationError("La fecha de traslado no puede ser anterior al inicio.")
    if not to_course.is_active:
        raise ValidationError("El curso destino está inactivo.")
    if getattr(to_course, "period", None) and not to_course.period.is_active:
        raise ValidationError("El período del curso destino no está activo.")
    exists_other_active = Enrollment.objects.filter(
        student_id=enrollment.student_id,
        is_active=True
    ).exclude(pk=enrollment.pk).exists()
    if exists_other_active:
        raise ValidationError("El estudiante ya posee otra matrícula activa distinta a la actual.")


def validate_bulk_student_ids(ids: Iterable[int]) -> list[int]:
    try:
        normalized = [int(x) for x in ids or []]
    except Exception:
        raise ValidationError("'student_ids' debe ser una lista de enteros.")
    if not normalized:
        raise ValidationError("'student_ids' no puede estar vacío.")
    return normalized

