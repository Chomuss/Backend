from __future__ import annotations

from datetime import date
from typing import Optional

from django.db.models import Q, QuerySet
from .models import Enrollment, EnrollmentMovement


# ======================================================
# Selectores simples 
# ======================================================
def get_enrollment(enrollment_id: int) -> Optional[Enrollment]:
    return Enrollment.objects.select_related("student", "course", "course__period").filter(id=enrollment_id).first()


def current_enrollment(student_id: int) -> Optional[Enrollment]:
    return (
        Enrollment.objects.select_related("student", "course", "course__period")
        .filter(student_id=student_id, is_active=True)
        .order_by("-start_date", "-id")
        .first()
    )


def list_enrollments_by_student(student_id: int, *, active: Optional[bool] = None) -> QuerySet[Enrollment]:
    qs = Enrollment.objects.select_related("student", "course", "course__period").filter(student_id=student_id)
    if active is not None:
        qs = qs.filter(is_active=active)
    return qs.order_by("-start_date", "-id")


def list_active_enrollments_by_course(course_id: int) -> QuerySet[Enrollment]:
    return (
        Enrollment.objects.select_related("student", "course", "course__period")
        .filter(course_id=course_id, is_active=True)
        .order_by("student__last_name", "student__first_name", "-start_date", "-id")
    )


def list_enrollments_between(start: date, end: date, *, course_id: Optional[int] = None, student_id: Optional[int] = None) -> QuerySet[Enrollment]:
    qs = (
        Enrollment.objects.select_related("student", "course", "course__period")
        .filter(start_date__lte=end)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=start))
    )
    if course_id is not None:
        qs = qs.filter(course_id=course_id)
    if student_id is not None:
        qs = qs.filter(student_id=student_id)
    return qs.order_by("-start_date", "-id")


def list_movements(enrollment_id: int) -> QuerySet[EnrollmentMovement]:
    return EnrollmentMovement.objects.select_related("actor", "from_course", "to_course").filter(enrollment_id=enrollment_id).order_by("-happened_at", "-id")
