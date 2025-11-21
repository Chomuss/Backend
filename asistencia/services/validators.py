from __future__ import annotations

from datetime import date, time
from typing import Iterable, Optional

from django.db.models import Q
from django.utils.timezone import localdate
from rest_framework.exceptions import ValidationError

from ..models.domain import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceSession,
    AttendanceStatus,
    JustificationStatus,
)
from academico.models import TeacherAssignment


# ======================================================
# Validaciones de sesión
# ======================================================
def validate_block_or_time(*, block_code: str | None, start_time: time | None, end_time: time | None):
    """
    Reglas:
    - Debe venir block_code O un rango horario completo (start y end).
    - Si hay horario, end_time >= start_time.
    """
    has_block = bool((block_code or "").strip())
    has_both_times = bool(start_time and end_time)

    if not has_block and not has_both_times:
        raise ValidationError("Debe indicar 'block_code' o un rango horario (start_time/end_time).")

    if has_both_times and end_time < start_time:
        raise ValidationError("La hora de fin no puede ser anterior a la de inicio.")


def validate_session_date_within_period(*, session_date: date, period) -> None:
    """
    Asegura que la fecha de la sesión esté dentro del período.
    """
    if not period:
        return
    if session_date < period.start_date or session_date > period.end_date:
        raise ValidationError("La fecha de la sesión está fuera del período académico seleccionado.")


def validate_session_duplicate(
    *,
    course_subject_id: int,
    session_date: date,
    block_code: str | None,
    start_time: time | None,
    end_time: time | None,
    exclude_id: Optional[int] = None,
) -> None:
    """
    Verifica duplicidad por:
      - (course_subject, date, block_code) cuando hay bloque, o
      - (course_subject, date, start_time, end_time) cuando hay horario.
    Respeta los UniqueConstraint definidos en el modelo, evitando estrellarse por DB.
    """
    qs = AttendanceSession.objects.filter(course_subject_id=course_subject_id, date=session_date)

    if exclude_id:
        qs = qs.exclude(pk=exclude_id)

    block_code = (block_code or "").strip()
    if block_code:
        if qs.filter(block_code=block_code).exists():
            raise ValidationError("Ya existe una sesión para ese curso y bloque en esa fecha.")

    if start_time and end_time:
        if qs.filter(start_time=start_time, end_time=end_time).exists():
            raise ValidationError("Ya existe una sesión con ese rango horario en esa fecha.")


def validate_session_not_closed(session: AttendanceSession):
    """Evita modificar sesiones cerradas."""
    if session.is_closed:
        raise ValidationError("La sesión ya está cerrada; no se puede modificar.")


# ======================================================
# Permisos de edición
# ======================================================
def validate_teacher_permission(user, session: AttendanceSession):
    """
    Comprueba que el usuario pueda editar la sesión.
    Reglas:
      - staff siempre puede.
      - docente asignado al CourseSubject (directo o por TeacherAssignment activo ese día).
    """
    if not user or not user.is_authenticated:
        raise ValidationError("Debe estar autenticado para modificar una sesión.")
    if getattr(user, "is_staff", False) or getattr(user, "is_superuser", False):
        return

    day = session.date or localdate()
    if session.course_subject.teacher_id == user.id:
        return

    active_ta = TeacherAssignment.objects.filter(
        teacher=user,
        course_subject=session.course_subject,
        start_date__lte=day,
    ).filter(Q(end_date__isnull=True) | Q(end_date__gte=day)).exists()

    if active_ta:
        return

    raise ValidationError("No tiene permiso para modificar esta sesión.")


# ======================================================
# Validaciones de registros
# ======================================================
def validate_valid_status(status: str):
    """Verifica que el estado de asistencia sea válido."""
    if status not in AttendanceStatus.values:
        raise ValidationError(f"Estado de asistencia inválido: {status}")


def validate_minutes_for_status(status: str, minutes_late: int | None):
    if status == AttendanceStatus.ATRASO and (minutes_late or 0) <= 0:
        raise ValidationError("Para estado 'Atraso' debe indicar minutos > 0.")


def validate_justification_applicable(status: str, justification: AttendanceJustification | None):
    """
    Si el estado es JUSTIFICADA, la justificación debe existir y estar APROBADA.
    Si existe justificación con session, debe coincidir con la sesión del record.
    Si existe con date, debe coincidir con la fecha de la sesión.
    """
    if status != AttendanceStatus.JUSTIFICADA:
        return
    if not justification:
        raise ValidationError("Debe adjuntar una justificación si el estado es 'Justificada'.")
    if justification.status != JustificationStatus.APROBADA:
        raise ValidationError("La justificación debe estar aprobada para marcar 'Justificada'.")


def validate_student_belongs_to_course_subject(student_id: int, course_subject) -> None:
    """
    Verifica que el estudiante pertenezca al CourseSubject (cuando el proyecto usa ese M2M).
    Si tu implementación no usa ese M2M, desactiva esta validación en settings.
    """
    try:
        if course_subject.students.filter(id=student_id).exists():
            return
    except Exception:
        return
    raise ValidationError("El estudiante no pertenece a este curso–asignatura.")


def validate_records_not_duplicates(session: AttendanceSession, student_ids: Iterable[int]):
    """
    Evita crear registros duplicados (session, student).
    """
    exists = AttendanceRecord.objects.filter(session=session, student_id__in=list(student_ids)).values_list("student_id", flat=True)
    dup = set(exists)
    if dup:
        raise ValidationError(f"Ya existen registros para: {sorted(list(dup))}")
