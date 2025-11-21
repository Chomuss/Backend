from __future__ import annotations

from django.db import models
from django.utils import timezone


# ==============================
# AttendanceSession
# ==============================
class AttendanceSessionQS(models.QuerySet):
    def open(self):
        return self.filter(is_closed=False)

    def closed(self):
        return self.filter(is_closed=True)

    def for_date(self, day):
        return self.filter(date=day)

    def today(self):
        return self.for_date(timezone.localdate())

    def for_period(self, period_id: int | None = None, period=None):
        if period is not None:
            return self.filter(period=period)
        if period_id is not None:
            return self.filter(period_id=period_id)
        return self

    def for_course_subject(self, cs_id: int | None = None, cs=None):
        if cs is not None:
            return self.filter(course_subject=cs)
        if cs_id is not None:
            return self.filter(course_subject_id=cs_id)
        return self


class AttendanceSessionManager(models.Manager.from_queryset(AttendanceSessionQS)):
    pass


# ==============================
# AttendanceJustification
# ==============================
class AttendanceJustificationQS(models.QuerySet):
    def pending(self):
        return self.filter(status="PEN")

    def approved(self):
        return self.filter(status="APR")

    def decided(self):
        return self.exclude(status="PEN")

    def for_student(self, student_id: int):
        return self.filter(student_id=student_id)

    def between(self, start_date, end_date):
        return self.filter(date__gte=start_date, date__lte=end_date)


class AttendanceJustificationManager(models.Manager.from_queryset(AttendanceJustificationQS)):
    pass


# ==============================
# AttendanceRecord
# ==============================
class AttendanceRecordQS(models.QuerySet):
    def present(self):
        return self.filter(status="P")

    def absent(self):
        return self.filter(status="A")

    def late(self):
        return self.filter(status="T")

    def justified(self):
        return self.filter(status="J")

    def eximida(self):
        return self.filter(status="E")

    def suspendida(self):
        return self.filter(status="S")

    def for_session(self, session_id: int):
        return self.filter(session_id=session_id)

    def for_student(self, student_id: int):
        return self.filter(student_id=student_id)

    def status_in(self, codes: list[str]):
        return self.filter(status__in=codes)


class AttendanceRecordManager(models.Manager.from_queryset(AttendanceRecordQS)):
    pass


# ==============================
# AttendanceSummary
# ==============================
class AttendanceSummaryQS(models.QuerySet):
    def for_period(self, period_id: int):
        return self.filter(period_id=period_id)

    def for_course_subject(self, cs_id: int):
        return self.filter(course_subject_id=cs_id)

    def for_student(self, student_id: int):
        return self.filter(student_id=student_id)


class AttendanceSummaryManager(models.Manager.from_queryset(AttendanceSummaryQS)):
    pass
