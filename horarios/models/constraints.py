from __future__ import annotations

from django.db import models
from django.db.models import Q

# ======================================================
# ROOM
# ======================================================
ROOM_CONSTRAINTS = [
    models.CheckConstraint(check=Q(capacity__gte=0), name="ck_room_capacity_nonneg"),
]
ROOM_INDEXES = [
    models.Index(fields=["is_active"], name="ix_room_active"),
    models.Index(fields=["code"], name="ix_room_code"),
]

# ======================================================
# BLOCK
# ======================================================
BLOCK_CONSTRAINTS = [
    models.CheckConstraint(check=Q(minutes__gte=0), name="ck_block_minutes_nonneg"),
]
BLOCK_INDEXES = [
    models.Index(fields=["start_time", "end_time"], name="ix_block_time_range"),
    models.Index(fields=["is_active"], name="ix_block_active"),
]

# ======================================================
# TIMETABLE ENTRY
# ======================================================
TT_CONSTRAINTS = [
    # día válido 1..7
    models.CheckConstraint(
        check=Q(day_of_week__gte=1) & Q(day_of_week__lte=7),
        name="ck_tt_day_1_7",
    ),
    models.UniqueConstraint(
        fields=["period", "course_subject", "day_of_week", "block"],
        condition=Q(is_active=True),
        name="uq_tt_cs_day_block_active",
    ),
    models.UniqueConstraint(
        fields=["period", "day_of_week", "block", "room"],
        condition=Q(is_active=True) & Q(room__isnull=False),
        name="uq_tt_room_day_block_active",
    ),
    models.UniqueConstraint(
        fields=["period", "day_of_week", "block", "teacher"],
        condition=Q(is_active=True) & Q(teacher__isnull=False),
        name="uq_tt_teacher_day_block_active",
    ),
]
TT_INDEXES = [
    models.Index(fields=["period", "course_subject"], name="ix_tt_period_cs"),
    models.Index(fields=["day_of_week", "block"], name="ix_tt_day_block"),
    models.Index(fields=["room"], name="ix_tt_room"),
    models.Index(fields=["teacher"], name="ix_tt_teacher"),
    models.Index(fields=["is_active"], name="ix_tt_active"),
]

# ======================================================
# EXCEPTION
# ======================================================
EXC_CONSTRAINTS = [
    models.CheckConstraint(
        check=Q(action__in=("CANCEL", "MOVE", "ROOM", "SUBSTITUTE")),
        name="ck_exc_action_valid",
    ),
]
EXC_INDEXES = [
    models.Index(fields=["date"], name="ix_exc_date"),
    models.Index(fields=["timetable", "date"], name="ix_exc_tt_date"),
]
