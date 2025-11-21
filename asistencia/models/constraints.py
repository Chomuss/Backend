from __future__ import annotations

from django.db import models

_JUST_STATUS = ("PEN", "APR", "REC", "ANU")


def attendance_session_constraints() -> list[models.BaseConstraint]:
    return [
        models.CheckConstraint(
            check=models.Q(end_time__isnull=True)
            | models.Q(start_time__isnull=True)
            | models.Q(end_time__gte=models.F("start_time")),
            name="ck_att_time_valid",
        ),
        models.UniqueConstraint(
            fields=["course_subject", "date", "block_code"],
            name="uq_att_session_cs_date_block",
            condition=models.Q(block_code__gt=""),
        ),
        models.UniqueConstraint(
            fields=["course_subject", "date", "start_time", "end_time"],
            name="uq_att_session_cs_date_time",
            condition=models.Q(start_time__isnull=False, end_time__isnull=False),
        ),
    ]


def attendance_justification_constraints() -> list[models.BaseConstraint]:
    return [
        models.CheckConstraint(
            check=models.Q(status__in=_JUST_STATUS),
            name="ck_attjust_status_valid",
        ),
    ]


def attendance_record_constraints() -> list[models.BaseConstraint]:
    return [
        models.UniqueConstraint(
            fields=["session", "student"],
            name="uq_att_record_session_student",
        ),
        models.CheckConstraint(
            check=models.Q(minutes_late__gte=0),
            name="ck_att_minutes_pos",
        ),
    ]


def attendance_summary_constraints() -> list[models.BaseConstraint]:
    return [
        models.UniqueConstraint(
            fields=["student", "course_subject", "period"],
            name="uq_attsum_unique_triplet",
        ),
    ]
