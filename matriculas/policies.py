from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable

from django.conf import settings

from academico.models import Course
from .models import Enrollment


# ======================================================
# Política de negocio
# ======================================================
@dataclass(frozen=True)
class MatriculasPolicy:
    allow_guardian_read: bool = True
    teacher_can_read: bool = True
    teacher_can_end: bool = False
    staff_groups: tuple[str, ...] = ("utp", "direccion")
    teacher_groups: tuple[str, ...] = ("docentes",)
    guardian_groups: tuple[str, ...] = ("apoderados",)


@lru_cache(maxsize=1)
def get_policy() -> MatriculasPolicy:
    cfg = getattr(settings, "MATRICULAS_POLICY", {}) or {}
    return MatriculasPolicy(
        allow_guardian_read=bool(cfg.get("ALLOW_GUARDIAN_READ", True)),
        teacher_can_read=bool(cfg.get("TEACHER_CAN_READ", True)),
        teacher_can_end=bool(cfg.get("TEACHER_CAN_END", False)),
        staff_groups=tuple(cfg.get("STAFF_GROUPS", ("utp", "direccion"))),
        teacher_groups=tuple(cfg.get("TEACHER_GROUPS", ("docentes",))),
        guardian_groups=tuple(cfg.get("GUARDIAN_GROUPS", ("apoderados",))),
    )


# ======================================================
# Checkers de rol/grupo
# ======================================================
def _in_any_group(user, names: Iterable[str]) -> bool:
    if not user or not user.is_authenticated:
        return False
    nset = [n for n in (names or []) if n]
    return user.groups.filter(name__in=nset).exists() if nset else False


def is_staffish(user) -> bool:
    pol = get_policy()
    return bool(
        user
        and user.is_authenticated
        and (
            user.is_staff
            or user.is_superuser
            or _in_any_group(user, pol.staff_groups)
        )
    )


def is_teacher(user) -> bool:
    pol = get_policy()
    return bool(
        user
        and user.is_authenticated
        and (
            getattr(user, "is_teacher", False)
            or _in_any_group(user, pol.teacher_groups)
        )
    )


def is_guardian(user) -> bool:
    pol = get_policy()
    return bool(
        user
        and user.is_authenticated
        and (
            getattr(user, "is_guardian", False)
            or _in_any_group(user, pol.guardian_groups)
        )
    )


# ======================================================
# Relaciones con curso / matrícula
# ======================================================
def is_teacher_of_course(user, course: Course) -> bool:
    """
    Docente jefe o imparte alguna CourseSubject del curso.
    """
    if not user or not user.is_authenticated or not course:
        return False
    if getattr(course, "homeroom_teacher_id", None) == user.id:
        return True
    return getattr(course, "course_subjects", None) and course.course_subjects.filter(teacher=user).exists()


def is_guardian_of_enrollment(user, enr: Enrollment) -> bool:
    """
    Es apoderado del estudiante vinculado a la matrícula.
    """
    if not user or not user.is_authenticated or not enr:
        return False
    s = getattr(enr, "student", None)
    return bool(s and s.guardians.filter(id=user.id).exists())


# ======================================================
# Decisiones de permiso
# ======================================================
def can_view_enrollment(user, enr: Enrollment) -> bool:
    pol = get_policy()
    if is_staffish(user):
        return True
    if pol.teacher_can_read and is_teacher(user) and is_teacher_of_course(user, enr.course):
        return True
    if pol.allow_guardian_read and is_guardian(user) and is_guardian_of_enrollment(user, enr):
        return True
    return False


def can_manage_enrollment(user, enr: Enrollment) -> bool:
    pol = get_policy()
    if is_staffish(user):
        return True
    if pol.teacher_can_end and is_teacher(user) and is_teacher_of_course(user, enr.course):
        return True
    return False
