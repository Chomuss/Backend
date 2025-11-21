# academico/policies.py
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

import re
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.db.models import Q


# ==========================================================
# Configuración (override desde settings.ACADEMICO_POLICIES)
# ==========================================================
DEFAULTS: Dict[str, Any] = {
    "MIN_GRADE": 0,
    "MAX_GRADE": 13,

    "SECTION_REGEX": r"^[A-Z0-9]{1,2}$",

    "COURSE_CAPACITY_MIN": 1,
    "COURSE_CAPACITY_MAX": 60,

    "WEEKLY_HOURS_MIN": 1,
    "WEEKLY_HOURS_MAX": 20,

    "MAX_SUBJECTS_PER_COURSE": 0,

    "DISALLOW_MULTIPLE_TITULAR": True,
    "DISALLOW_OVERLAP_SAME_CS": True,

    "ONLY_ONE_ACTIVE_ENROLLMENT": True,

    "ENFORCE_CAPACITY_ON_ENROLL": True,

    "EVENTS_MUST_BE_WITHIN_PERIOD": True,
}

CFG: Dict[str, Any] = {**DEFAULTS, **getattr(settings, "ACADEMICO_POLICIES", {})}


# ==========================================================
# Estructura de decisión (útil para comandos y vistas)
# ==========================================================
@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)


def allow(**extra) -> Decision:
    return Decision(True, None, extra)


def deny(msg: str, **extra) -> Decision:
    return Decision(False, msg, extra)


def ensure(decision: Decision) -> None:
    """Levanta ValidationError si la decisión es denegada."""
    if not decision.allowed:
        raise ValidationError(decision.reason or "Operación no permitida por política.")


# ==========================================================
# Normalizaciones y checks simples
# ==========================================================
_SECTION_RE = re.compile(CFG["SECTION_REGEX"])


def normalize_section(section: str) -> str:
    s = (section or "").strip().upper()
    if not _SECTION_RE.match(s):
        raise ValidationError("Sección inválida. Use 1–2 caracteres A–Z/0–9.")
    return s


def validate_grade(grade: int) -> None:
    if grade < CFG["MIN_GRADE"] or grade > CFG["MAX_GRADE"]:
        raise ValidationError(f"Nivel fuera de rango permitido [{CFG['MIN_GRADE']}–{CFG['MAX_GRADE']}].")


def validate_capacity(capacity: int) -> None:
    if capacity < CFG["COURSE_CAPACITY_MIN"] or capacity > CFG["COURSE_CAPACITY_MAX"]:
        raise ValidationError(
            f"Cupos fuera de rango [{CFG['COURSE_CAPACITY_MIN']}–{CFG['COURSE_CAPACITY_MAX']}]."
        )


def validate_weekly_hours(hours: int) -> None:
    if hours < CFG["WEEKLY_HOURS_MIN"] or hours > CFG["WEEKLY_HOURS_MAX"]:
        raise ValidationError(
            f"Horas semanales fuera de rango [{CFG['WEEKLY_HOURS_MIN']}–{CFG['WEEKLY_HOURS_MAX']}]."
        )


def validate_period_dates(start, end) -> None:
    if start and end and end < start:
        raise ValidationError("La fecha fin no puede ser anterior a la fecha inicio.")


# ==========================================================
# Reglas de negocio — Períodos
# ==========================================================
def can_set_period_active(period) -> Decision:
    """
    Permite activar un período si no existe otro activo.
    (Existe UniqueConstraint, pero esto ofrece error legible previo al save)
    """
    from .models.domain import AcademicPeriod  
    qs = AcademicPeriod.objects.active()
    if period.pk:
        qs = qs.exclude(pk=period.pk)
    if qs.exists():
        return deny("Ya existe otro período activo.")
    return allow()


def event_within_period(period, start_dt, end_dt) -> Decision:
    if not CFG["EVENTS_MUST_BE_WITHIN_PERIOD"]:
        return allow()
    if start_dt.date() < period.start_date or end_dt.date() > period.end_date:
        return deny("El evento debe ocurrir dentro del rango del período académico.")
    return allow()


# ==========================================================
# Reglas de negocio — Cursos y Asignaturas
# ==========================================================
def can_add_subject_to_course(course, *, current_subjects_count: int) -> Decision:
    """
    Controla la cantidad total de CourseSubject por curso si hay un máximo configurado.
    """
    max_subj = CFG["MAX_SUBJECTS_PER_COURSE"]
    if max_subj and current_subjects_count >= max_subj:
        return deny(f"El curso ya alcanzó el máximo de asignaturas permitidas ({max_subj}).")
    return allow()


# ==========================================================
# Reglas de negocio — Asignaciones de docentes
# ==========================================================
def _dates_overlap(a_start, a_end, b_start, b_end) -> bool:
    """
    Solapamiento inclusivo: (a_start <= b_end) y (b_start <= a_end)
    Considera None como abierto.
    """
    a_e = a_end or timezone.datetime.max.date()
    b_e = b_end or timezone.datetime.max.date()
    return (a_start <= b_e) and (b_start <= a_e)


def can_assign_teacher(course_subject, teacher, start_date, end_date, *, role: str) -> Decision:
    """
    - Impide más de un TITULAR simultáneo en el mismo CourseSubject (opcional).
    - Impide solapar al mismo teacher con la MISMA course_subject (opcional).
    """
    from models.domain import TeacherAssignment, TeacherRole

    if CFG["DISALLOW_MULTIPLE_TITULAR"] and role == TeacherRole.TITULAR:
        qs = TeacherAssignment.objects.filter(course_subject=course_subject, role=TeacherRole.TITULAR)
        if course_subject.pk:
            for ta in qs.only("start_date", "end_date"):
                if _dates_overlap(start_date, end_date, ta.start_date, ta.end_date):
                    return deny("Ya existe un Titular activo en este curso/asignatura para ese rango.")
                
    if CFG["DISALLOW_OVERLAP_SAME_CS"]:
        qs = TeacherAssignment.objects.filter(course_subject=course_subject, teacher=teacher)
        for ta in qs.only("start_date", "end_date"):
            if _dates_overlap(start_date, end_date, ta.start_date, ta.end_date):
                return deny("El docente ya tiene una asignación solapada en este curso/asignatura.")

    return allow()


# ==========================================================
# Reglas de negocio — Matrículas
# ==========================================================
def course_free_slots(course) -> int:
    """Retorna cupos disponibles considerando matrículas activas."""
    from .models.domain import Enrollment
    active_count = Enrollment.objects.filter(course=course, is_active=True).count()
    return max(0, int(course.capacity) - active_count)


def can_enroll(student, course) -> Decision:
    """
    - Una matrícula activa por estudiante (refuerzo).
    - Capacidad del curso (si está habilitada).
    - Período del curso debe estar activo (recomendado).
    """
    from .models.domain import Enrollment

    if CFG["ONLY_ONE_ACTIVE_ENROLLMENT"]:
        if Enrollment.objects.filter(student=student, is_active=True).exists():
            return deny("El estudiante ya posee una matrícula activa.")

    if CFG["ENFORCE_CAPACITY_ON_ENROLL"]:
        if course_free_slots(course) <= 0:
            return deny("El curso no tiene cupos disponibles.")

    if hasattr(course.period, "is_active") and not course.period.is_active:
        return deny("El período del curso no está activo.")

    return allow()


def can_unenroll(enrollment) -> Decision:
    """Permite finalizar matrícula si ya está activa y no está finalizada."""
    if not enrollment.is_active:
        return deny("La matrícula ya está inactiva.")
    return allow()


# ==========================================================
# Utilidades
# ==========================================================
def summarize_effective_policies() -> Dict[str, Any]:
    """
    Devuelve las políticas efectivas (útil para DEBUG/diagnóstico o documentación).
    """
    return dict(CFG)
