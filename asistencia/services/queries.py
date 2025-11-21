from __future__ import annotations

from datetime import date

from django.db.models import Q, QuerySet, Count
from django.utils.timezone import localdate

from ..models.domain import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceSession,
    AttendanceStatus,
    JustificationStatus,
)


# ======================================================
# AttendanceSession
# ======================================================
def sessions_qs() -> QuerySet[AttendanceSession]:
    return (
        AttendanceSession.objects.select_related(
            "period",
            "course_subject",
            "course_subject__course",
            "course_subject__subject",
            "taken_by",
        )
        .all()
        .order_by("-date", "course_subject__course__grade", "course_subject__course__section")
    )


def sessions_for_period(period_id: int) -> QuerySet[AttendanceSession]:
    return sessions_qs().filter(period_id=period_id)


def sessions_for_course_subject(cs_id: int) -> QuerySet[AttendanceSession]:
    return sessions_qs().filter(course_subject_id=cs_id)


def sessions_between(start: date, end: date, *, cs_id: int | None = None, open_only: bool | None = None) -> QuerySet[AttendanceSession]:
    qs = sessions_qs().filter(date__gte=start, date__lte=end)
    if cs_id is not None:
        qs = qs.filter(course_subject_id=cs_id)
    if open_only is True:
        qs = qs.filter(is_closed=False)
    if open_only is False:
        qs = qs.filter(is_closed=True)
    return qs


def sessions_today_for_teacher(user) -> QuerySet[AttendanceSession]:
    """
    Sesiones del día en las que el usuario es docente (directo o por TeacherAssignment activo).
    """
    today = localdate()
    qs = sessions_qs().filter(date=today).filter(
        Q(course_subject__teacher=user)
        | Q(course_subject__teacher_assignments__teacher=user, course_subject__teacher_assignments__start_date__lte=today)
        & (Q(course_subject__teacher_assignments__end_date__isnull=True) | Q(course_subject__teacher_assignments__end_date__gte=today))
    )
    return qs.distinct()


# ======================================================
# AttendanceRecord
# ======================================================
def records_qs() -> QuerySet[AttendanceRecord]:
    return (
        AttendanceRecord.objects.select_related(
            "session",
            "session__course_subject",
            "session__period",
            "student",
            "justification",
        )
        .all()
        .order_by("student_id")
    )


def records_for_session(session_id: int) -> QuerySet[AttendanceRecord]:
    return records_qs().filter(session_id=session_id)


def records_for_student_between(student_id: int, start: date, end: date) -> QuerySet[AttendanceRecord]:
    return records_qs().filter(student_id=student_id, session__date__gte=start, session__date__lte=end)


def aggregate_counts_for_session(session_id: int) -> dict:
    """
    Devuelve conteos por estado para una sesión.
    """
    qs = records_for_session(session_id)
    by_status = (
        qs.values("status")
        .annotate(n=Count("id"))
        .order_by()
    )
    base = {k: 0 for k in AttendanceStatus.values}
    total = 0
    for row in by_status:
        base[row["status"]] = row["n"]
        total += row["n"]
    base["total"] = total
    return base


# ======================================================
# AttendanceJustification
# ======================================================
def justifications_qs() -> QuerySet[AttendanceJustification]:
    return (
        AttendanceJustification.objects.select_related(
            "student", "session", "submitted_by", "decided_by"
        )
        .all()
        .order_by("-created_at")
    )


def pending_justifications() -> QuerySet[AttendanceJustification]:
    return justifications_qs().filter(status=JustificationStatus.PENDIENTE)


def justifications_for_student_between(student_id: int, start: date, end: date) -> QuerySet[AttendanceJustification]:
    return justifications_qs().filter(student_id=student_id, date__gte=start, date__lte=end)


def approved_justifications_for_date(cs_id: int, day: date) -> QuerySet[AttendanceJustification]:
    """
    Justificaciones aprobadas para el día (útil para aplicar a registros del día).
    """
    return justifications_qs().filter(
        status=JustificationStatus.APROBADA, date=day
    ).filter(
        Q(session__course_subject_id=cs_id) | Q(session__isnull=True)
    )
