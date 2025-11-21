from __future__ import annotations

from typing import Optional, Union

from django.db.models import Q, QuerySet, Prefetch
from django.utils.timezone import now

from ..models.domain import (
    AcademicCalendarEvent,
    AcademicPeriod,
    Course,
    CourseSubject,
    Subject,
    TeacherAssignment,
)

PeriodKey = Union[int, str]


# =========================
# Helpers
# =========================
def _resolve_period(key: PeriodKey | None) -> Optional[AcademicPeriod]:
    if key is None:
        return None
    if isinstance(key, int) or (isinstance(key, str) and key.isdigit()):
        return AcademicPeriod.objects.filter(id=int(key)).first()
    return AcademicPeriod.objects.filter(name=str(key)).first()


# =========================
# AcademicPeriod
# =========================
def periods_qs(*, active: bool | None = None) -> QuerySet[AcademicPeriod]:
    qs = AcademicPeriod.objects.all().order_by("-start_date", "name")
    if active is not None:
        qs = qs.filter(is_active=active)
    return qs


def current_period() -> Optional[AcademicPeriod]:
    return AcademicPeriod.objects.active().order_by("-start_date", "-id").first()


def period_by_key(key: PeriodKey) -> Optional[AcademicPeriod]:
    return _resolve_period(key)


# =========================
# Course
# =========================
def courses_base_qs() -> QuerySet[Course]:
    return Course.objects.select_related("period", "homeroom_teacher")


def courses_filter(
    *,
    period: PeriodKey | None = None,
    grade: int | None = None,
    section: str | None = None,
    active: bool | None = None,
    search: str | None = None,
) -> QuerySet[Course]:
    qs = courses_base_qs()
    if period is not None:
        p = _resolve_period(period)
        qs = qs.filter(period=p) if p else qs.none()
    if grade is not None:
        qs = qs.filter(grade=grade)
    if section:
        qs = qs.filter(section=str(section).upper())
    if active is not None:
        qs = qs.filter(is_active=active)
    if search:
        v = search.strip()
        qs = qs.filter(
            Q(alias__icontains=v) | Q(section__icontains=v) | Q(period__name__icontains=v)
        )
    return qs.order_by("period__start_date", "grade", "section", "id")


def course_by_natural_key(*, period: PeriodKey, grade: int, section: str) -> Optional[Course]:
    p = _resolve_period(period)
    if not p:
        return None
    return courses_base_qs().filter(period=p, grade=grade, section=str(section).upper()).first()


# =========================
# Subject
# =========================
def subjects_base_qs() -> QuerySet[Subject]:
    return Subject.objects.all()


def subject_by_code(code: str) -> Optional[Subject]:
    return subjects_base_qs().filter(code=str(code).strip()).first()


def subjects_filter(
    *,
    area: str | None = None,
    active: bool | None = None,
    search: str | None = None,
) -> QuerySet[Subject]:
    qs = subjects_base_qs()
    if area:
        qs = qs.filter(area=area)
    if active is not None:
        qs = qs.filter(active=active)
    if search:
        v = search.strip()
        qs = qs.filter(Q(name__icontains=v) | Q(short_name__icontains=v) | Q(code__icontains=v))
    return qs.order_by("name", "id")


# =========================
# CourseSubject
# =========================
def course_subjects_base_qs() -> QuerySet[CourseSubject]:
    return CourseSubject.objects.select_related(
        "course", "course__period", "subject", "teacher"
    ).prefetch_related(Prefetch("students"))


def course_subjects_filter(
    *,
    course: int | None = None,
    subject: int | None = None,
    period: PeriodKey | None = None,
    subject_code: str | None = None,
    subject_name_icontains: str | None = None,
    teacher_username_icontains: str | None = None,
    active: bool | None = None,
) -> QuerySet[CourseSubject]:
    qs = course_subjects_base_qs()
    if course is not None:
        qs = qs.filter(course_id=course)
    if subject is not None:
        qs = qs.filter(subject_id=subject)
    if period is not None:
        p = _resolve_period(period)
        qs = qs.filter(course__period=p) if p else qs.none()
    if subject_code:
        qs = qs.filter(subject__code__icontains=subject_code.strip())
    if subject_name_icontains:
        qs = qs.filter(subject__name__icontains=subject_name_icontains.strip())
    if teacher_username_icontains:
        qs = qs.filter(teacher__username__icontains=teacher_username_icontains.strip())
    if active is not None:
        qs = qs.filter(active=active)
    return qs.order_by("course__grade", "course__section", "subject__name", "id")


def course_subjects_for_student(student_id: int) -> QuerySet[CourseSubject]:
    return course_subjects_base_qs().filter(students__id=student_id).distinct()


# =========================
# TeacherAssignment
# =========================
def teacher_assignments_base_qs() -> QuerySet[TeacherAssignment]:
    return TeacherAssignment.objects.select_related(
        "course_subject", "course_subject__course", "course_subject__subject", "teacher"
    )


def teacher_assignments_filter(
    *,
    teacher_id: int | None = None,
    course_subject_id: int | None = None,
    role: str | None = None,
    only_active_today: bool = False,
) -> QuerySet[TeacherAssignment]:
    qs = teacher_assignments_base_qs()
    if teacher_id is not None:
        qs = qs.filter(teacher_id=teacher_id)
    if course_subject_id is not None:
        qs = qs.filter(course_subject_id=course_subject_id)
    if role:
        qs = qs.filter(role=role)
    if only_active_today:
        today = now().date()
        qs = qs.filter(start_date__lte=today).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=today)
        )
    return qs.order_by("-start_date", "-id")


def active_course_subjects_for_teacher(
    teacher_id: int, *, period: PeriodKey | None = None
) -> QuerySet[CourseSubject]:
    today = now().date()
    active_assignments = (
        teacher_assignments_base_qs()
        .filter(teacher_id=teacher_id, start_date__lte=today)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
        .values_list("course_subject_id", flat=True)
    )
    qs = course_subjects_base_qs().filter(id__in=active_assignments, active=True)
    if period is not None:
        p = _resolve_period(period)
        qs = qs.filter(course__period=p) if p else qs.none()
    return qs


# =========================
# Academic Calendar
# =========================
def calendar_events_filter(
    *,
    period: PeriodKey | None = None,
    event_type: str | None = None,
    start_after=None,
    start_before=None,
) -> QuerySet[AcademicCalendarEvent]:
    qs = AcademicCalendarEvent.objects.select_related("period")
    if period is not None:
        p = _resolve_period(period)
        qs = qs.filter(period=p) if p else qs.none()
    if event_type:
        qs = qs.filter(event_type=event_type)
    if start_after is not None:
        qs = qs.filter(start__gte=start_after)
    if start_before is not None:
        qs = qs.filter(start__lte=start_before)
    return qs.order_by("start", "id")


__all__ = [
    "PeriodKey",
    "periods_qs",
    "current_period",
    "period_by_key",
    "courses_base_qs",
    "courses_filter",
    "course_by_natural_key",
    "subjects_base_qs",
    "subject_by_code",
    "subjects_filter",
    "course_subjects_base_qs",
    "course_subjects_filter",
    "course_subjects_for_student",
    "teacher_assignments_base_qs",
    "teacher_assignments_filter",
    "active_course_subjects_for_teacher",
    "calendar_events_filter",
]
