from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from django.db.models import Q
from django.utils.timezone import localdate

from academico.models import TeacherAssignment
from .models.domain import AttendanceRecord, AttendanceSession


# ======================================================
# Helpers de rol
# ======================================================
def is_staffish(user) -> bool:
    return bool(user and user.is_authenticated and (user.is_staff or user.is_superuser))


def is_utp_or_direccion(user) -> bool:
    if not user or not user.is_authenticated:
        return False
    return user.groups.filter(name__in=["utp", "direccion"]).exists()


def is_teacher(user) -> bool:
    if not user or not user.is_authenticated:
        return False
    return getattr(user, "is_teacher", False) or user.groups.filter(name="docentes").exists()


def is_guardian(user) -> bool:
    if not user or not user.is_authenticated:
        return False
    return getattr(user, "is_guardian", False) or user.groups.filter(name="apoderados").exists()


def is_teacher_of_course_subject(user, course_subject, on_date=None) -> bool:
    """
    Verdadero si el usuario:
    - es el teacher directo del CourseSubject, o
    - tiene una TeacherAssignment activa en esa fecha.
    """
    if not user or not user.is_authenticated:
        return False
    if course_subject.teacher_id == user.id:
        return True
    day = on_date or localdate()
    return TeacherAssignment.objects.filter(
        teacher=user,
        course_subject=course_subject,
        start_date__lte=day,
    ).filter(Q(end_date__isnull=True) | Q(end_date__gte=day)).exists()


def is_guardian_of_student(user, student) -> bool:
    if not user or not user.is_authenticated:
        return False
    try:
        return student.guardians.filter(id=user.id).exists()
    except Exception:
        return False


# ======================================================
# Política
# ======================================================
@dataclass(frozen=True)
class AttendancePolicy:
    allow_guardian_read: bool = True
    teacher_can_read: bool = True
    teacher_can_write: bool = True
    utp_can_manage: bool = True
    staff_can_manage: bool = True


def get_policy() -> AttendancePolicy:
    """
    Punto único para ajustar la política si lo necesitas (flags, A/B, settings).
    """
    return AttendancePolicy()


# ======================================================
# Chequeos por objeto
# ======================================================
def can_view_session(user, session: AttendanceSession) -> bool:
    pol = get_policy()
    if is_staffish(user) or is_utp_or_direccion(user):
        return True
    if pol.teacher_can_read and is_teacher_of_course_subject(user, session.course_subject, on_date=session.date):
        return True
    if pol.allow_guardian_read and is_guardian(user):
        # Apoderado puede ver la sesión si su estudiante tiene registro en ella
        return AttendanceRecord.objects.filter(session=session, student__guardians=user).exists()
    return False


def can_edit_session(user, session: AttendanceSession) -> bool:
    if session.is_closed:
        return False
    pol = get_policy()
    if is_staffish(user) or is_utp_or_direccion(user):
        return True
    if pol.teacher_can_write and is_teacher_of_course_subject(user, session.course_subject, on_date=session.date):
        return True
    return False


def can_view_record(user, record: AttendanceRecord) -> bool:
    pol = get_policy()
    if is_staffish(user) or is_utp_or_direccion(user):
        return True
    if pol.teacher_can_read and is_teacher_of_course_subject(user, record.session.course_subject, on_date=record.session.date):
        return True
    if pol.allow_guardian_read and is_guardian(user) and is_guardian_of_student(user, record.student):
        return True
    return False


def can_edit_record(user, record: AttendanceRecord) -> bool:
    if record.session.is_closed:
        return False
    pol = get_policy()
    if is_staffish(user) or is_utp_or_direccion(user):
        return True
    if pol.teacher_can_write and is_teacher_of_course_subject(user, record.session.course_subject, on_date=record.session.date):
        return True
    return False
