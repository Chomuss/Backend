from __future__ import annotations

from datetime import date
from typing import Optional

from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from academico.models import Course, Student
from ..models import Enrollment, EnrollmentMovement


# ======================================================
# Base QuerySets
# ======================================================
def enrollments_base_qs() -> QuerySet[Enrollment]:
    return Enrollment.objects.select_related("student", "course", "course__period", "withdrawal_reason")


def movements_base_qs() -> QuerySet[EnrollmentMovement]:
    return EnrollmentMovement.objects.select_related("enrollment", "actor", "from_course", "to_course")


# ======================================================
# Listas comunes
# ======================================================
def enrollments_for_course(course_id: int, *, active: Optional[bool] = None) -> QuerySet[Enrollment]:
    qs = enrollments_base_qs().filter(course_id=course_id)
    if active is not None:
        qs = qs.filter(is_active=active)
    return qs.order_by("-start_date", "-id")


def enrollments_for_student(student_id: int, *, active: Optional[bool] = None) -> QuerySet[Enrollment]:
    qs = enrollments_base_qs().filter(student_id=student_id)
    if active is not None:
        qs = qs.filter(is_active=active)
    return qs.order_by("-start_date", "-id")


def enrollments_active_today(*, course_id: Optional[int] = None) -> QuerySet[Enrollment]:
    today = timezone.localdate()
    qs = enrollments_base_qs().filter(start_date__lte=today).filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
    if course_id is not None:
        qs = qs.filter(course_id=course_id)
    return qs


def roster_for_course(course_id: int) -> QuerySet[Student]:
    """
    Devuelve estudiantes con matrícula ACTIVA en el curso.
    """
    active_enr = enrollments_for_course(course_id, active=True).values("student_id")
    return Student.objects.filter(id__in=active_enr).order_by("last_name", "first_name")


def movements_for_enrollment(enrollment_id: int) -> QuerySet[EnrollmentMovement]:
    return movements_base_qs().filter(enrollment_id=enrollment_id).order_by("-happened_at", "-id")


# ======================================================
# Búsquedas por rango temporal
# ======================================================
def enrollments_between(start: date, end: date, *, course_id: Optional[int] = None, student_id: Optional[int] = None) -> QuerySet[Enrollment]:
    qs = enrollments_base_qs().filter(start_date__lte=end).filter(Q(end_date__isnull=True) | Q(end_date__gte=start))
    if course_id is not None:
        qs = qs.filter(course_id=course_id)
    if student_id is not None:
        qs = qs.filter(student_id=student_id)
    return qs.order_by("-start_date", "-id")


# ======================================================
# Estadísticas rápidas
# ======================================================
def course_enrollment_counts(course_ids: list[int]) -> QuerySet[Course]:
    """
    Retorna Courses con anotaciones:
      - active_enrollments
      - total_enrollments
    """
    return (
        Course.objects.filter(id__in=course_ids)
        .annotate(
            total_enrollments=Count("enrollments"),
            active_enrollments=Count("enrollments", filter=Q(enrollments__is_active=True)),
        )
        .select_related("period")
    )
