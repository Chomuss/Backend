from __future__ import annotations

from django.db import models
from django.utils.timezone import localdate


# ==============================
# AcademicPeriod
# ==============================
class AcademicPeriodQS(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def current(self):
        return self.active().order_by("-start_date", "-id").first()


class AcademicPeriodManager(models.Manager.from_queryset(AcademicPeriodQS)):
    pass


# ==============================
# Course
# ==============================
class CourseQS(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)


class CourseManager(models.Manager.from_queryset(CourseQS)):
    pass


# ==============================
# Subject
# ==============================
class SubjectQS(models.QuerySet):
    def active(self):
        return self.filter(active=True)


class SubjectManager(models.Manager.from_queryset(SubjectQS)):
    pass


# ==============================
# CourseSubject
# ==============================
class CourseSubjectQS(models.QuerySet):
    def active(self):
        return self.filter(active=True)


class CourseSubjectManager(models.Manager.from_queryset(CourseSubjectQS)):
    pass


# ==============================
# TeacherAssignment
# ==============================
class TeacherAssignmentQS(models.QuerySet):
    def active_today(self, today=None):
        d = today or localdate()
        return self.filter(start_date__lte=d).filter(
            models.Q(end_date__isnull=True) | models.Q(end_date__gte=d)
        )


class TeacherAssignmentManager(models.Manager.from_queryset(TeacherAssignmentQS)):
    pass


# ==============================
# Student
# ==============================
class StudentQS(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)


class StudentManager(models.Manager.from_queryset(StudentQS)):
    pass


# ==============================
# Enrollment
# ==============================
class EnrollmentQS(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)


class EnrollmentManager(models.Manager.from_queryset(EnrollmentQS)):
    pass
