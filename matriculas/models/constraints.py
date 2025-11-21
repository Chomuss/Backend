from __future__ import annotations

from django.db import models


# ======================================================
# Constraints e índices reutilizables
# ======================================================
ENROLLMENT_CONSTRAINTS = [
    # Fechas válidas: end >= start o end es null
    models.CheckConstraint(
        check=models.Q(end_date__isnull=True) | models.Q(end_date__gte=models.F("start_date")),
        name="ck_mat_enr_dates_valid",
    ),
    # Una sola matrícula activa por estudiante
    models.UniqueConstraint(
        fields=["student"],
        name="uq_mat_enr_only_one_active",
        condition=models.Q(is_active=True),
    ),
    # Evitar duplicado exacto por inicio
    models.UniqueConstraint(
        fields=["student", "course", "start_date"],
        name="uq_mat_enr_unique_by_start",
    ),
]

ENROLLMENT_INDEXES = [
    models.Index(fields=["student", "is_active"], name="ix_mat_enr_student_active"),
    models.Index(fields=["course", "is_active"], name="ix_mat_enr_course_active"),
]

MOVEMENT_INDEXES = [
    models.Index(fields=["enrollment", "happened_at"], name="ix_mat_move_enr_ts"),
    models.Index(fields=["movement_type", "happened_at"], name="ix_mat_move_type_ts"),
]
