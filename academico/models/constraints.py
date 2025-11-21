from __future__ import annotations

from django.db import models


# ==============================
# AcademicPeriod
# ==============================
PERIOD_CONSTRAINTS = [
    models.CheckConstraint(
        check=models.Q(end_date__gte=models.F("start_date")),
        name="ck_periodo_fechas_validas",
    ),
    models.UniqueConstraint(
        fields=["is_active"], name="uq_periodo_unico_activo", condition=models.Q(is_active=True)
    ),
]

PERIOD_INDEXES = []


# ==============================
# Course
# ==============================
COURSE_CONSTRAINTS = [
    models.UniqueConstraint(
        fields=["period", "grade", "section"], name="uq_course_period_grade_section"
    ),
]
COURSE_INDEXES = [
    models.Index(fields=["period", "grade", "section"], name="ix_course_period_grade_section"),
    models.Index(fields=["is_active"], name="ix_course_active"),
]


# ==============================
# Subject
# ==============================
SUBJECT_CONSTRAINTS = []
SUBJECT_INDEXES = [
    models.Index(fields=["area", "active"], name="ix_subject_area_active"),
]


# ==============================
# CourseSubject
# ==============================
COURSE_SUBJECT_CONSTRAINTS = [
    models.UniqueConstraint(fields=["course", "subject"], name="uq_course_subject_unique"),
    models.CheckConstraint(check=models.Q(weekly_hours__gte=1), name="ck_cs_weekly_hours_pos"),
]
COURSE_SUBJECT_INDEXES = [
    models.Index(fields=["course", "active"], name="ix_cs_course_active"),
    models.Index(fields=["teacher"], name="ix_cs_teacher"),
]


# ==============================
# TeacherAssignment
# ==============================
TEACHER_ASSIGN_CONSTRAINTS = [
    models.UniqueConstraint(
        fields=["course_subject", "teacher", "start_date"], name="uq_ta_unique_by_start"
    ),
    models.CheckConstraint(
        check=models.Q(end_date__isnull=True) | models.Q(end_date__gte=models.F("start_date")),
        name="ck_ta_dates_valid",
    ),
]
TEACHER_ASSIGN_INDEXES = [
    models.Index(fields=["teacher", "start_date"], name="ix_ta_teacher_start"),
]


# ==============================
# Student
# ==============================
STUDENT_CONSTRAINTS = []
STUDENT_INDEXES = [
    models.Index(fields=["is_active"], name="ix_student_active"),
    models.Index(fields=["last_name", "first_name"], name="ix_student_name"),
    models.Index(fields=["risk_level"], name="ix_student_risk"),
]


# ==============================
# Enrollment
# ==============================
ENROLLMENT_CONSTRAINTS = [
    models.CheckConstraint(
        check=models.Q(end_date__isnull=True) | models.Q(end_date__gte=models.F("start_date")),
        name="ck_enroll_dates_valid",
    ),
    models.UniqueConstraint(
        fields=["student"],
        name="uq_student_only_one_active_enrollment",
        condition=models.Q(is_active=True),
    ),
    models.UniqueConstraint(
        fields=["student", "course", "start_date"], name="uq_enroll_unique_by_start"
    ),
]
ENROLLMENT_INDEXES = [
    models.Index(fields=["student", "is_active"], name="ix_enroll_student_active"),
    models.Index(fields=["course", "is_active"], name="ix_enroll_course_active"),
]
