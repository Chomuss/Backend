from __future__ import annotations

from typing import Optional

from django.db import models
from django.db.models import Q
from django.utils import timezone


# ======================================================
# Enrollment QS/Manager
# ======================================================
class EnrollmentQS(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def ended(self):
        return self.filter(is_active=False)

    def in_course(self, course_id: int):
        return self.filter(course_id=course_id)

    def for_student(self, student_id: int):
        return self.filter(student_id=student_id)

    def in_period(self, period):
        """
        period: id (int) o instancia (con pk)
        """
        if period is None:
            return self.none()
        pid = getattr(period, "pk", period)
        return self.filter(course__period_id=pid)

    def at_date(self, date):
        """
        Activas en una fecha: start <= date y (end is null o end >= date).
        """
        return self.filter(start_date__lte=date).filter(Q(end_date__isnull=True) | Q(end_date__gte=date))

    def between(self, start, end):
        """
        Matrículas que se superponen con un rango [start, end].
        """
        return self.filter(start_date__lte=end).filter(Q(end_date__isnull=True) | Q(end_date__gte=start))

    def current_for_student(self, student_id: int) -> Optional["EnrollmentQS"]:
        return self.for_student(student_id).active().order_by("-start_date", "-id").first()


class EnrollmentManager(models.Manager.from_queryset(EnrollmentQS)):
    def active_today(self):
        return self.get_queryset().at_date(timezone.localdate())


# ======================================================
# EnrollmentMovement QS/Manager
# ======================================================
class MovementQS(models.QuerySet):
    def for_enrollment(self, enrollment_id: int):
        return self.filter(enrollment_id=enrollment_id)

    def of_type(self, movement_type: str):
        return self.filter(movement_type=movement_type)


class MovementManager(models.Manager.from_queryset(MovementQS)):
    pass
