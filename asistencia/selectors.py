from __future__ import annotations

from datetime import date
from django.utils.timezone import localdate

from .services import queries as q
from .models.domain import AttendanceSession


# ======================================================
# Selectores de alto nivel
# ======================================================
def get_session_by_natural_key(
    *,
    course_subject_id: int,
    day: date,
    block_code: str | None = None,
    start_time=None,
    end_time=None,
) -> AttendanceSession | None:
    """
    Busca por (cs, date, block) o por (cs, date, start, end).
    """
    block = (block_code or "").strip()
    base = q.sessions_for_course_subject(course_subject_id).filter(date=day)
    if block:
        return base.filter(block_code=block).first()
    if start_time and end_time:
        return base.filter(start_time=start_time, end_time=end_time).first()
    return None


def sessions_for_user_today(user, *, open_only: bool | None = None):
    """
    Sesiones visibles para un docente hoy (directo/assignments).
    """
    qs = q.sessions_today_for_teacher(user)
    if open_only is True:
        qs = qs.filter(is_closed=False)
    elif open_only is False:
        qs = qs.filter(is_closed=True)
    return qs


def overview_for_course_subject_between(cs_id: int, start: date, end: date) -> dict:
    """
    Resumen simple de asistencia (conteo de sesiones y registros) para un rango.
    """
    sessions = q.sessions_between(start, end, cs_id=cs_id)
    total_sessions = sessions.count()
    recs = (q.records_qs().filter(session__in=sessions))
    total_records = recs.count()
    return {
        "course_subject_id": cs_id,
        "start": start,
        "end": end,
        "sessions": total_sessions,
        "records": total_records,
    }
