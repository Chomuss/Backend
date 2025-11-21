from __future__ import annotations

from decimal import Decimal

from django.db import models

# =========================================================
# Constraints / Indexes centralizados
# =========================================================

EVALUATION_CONSTRAINTS = [
    models.CheckConstraint(
        check=models.Q(weight__gte=0) & models.Q(weight__lte=100),
        name="ck_eval_weight_range",
    ),
    models.UniqueConstraint(
        fields=["course_subject", "period", "title"],
        name="uq_eval_title_per_cs_period",
    ),
]

EVALUATION_INDEXES = [
    models.Index(
        fields=["course_subject", "period", "date"],
        name="ix_eval_cs_period_date",
    ),
    models.Index(fields=["is_published", "is_locked"], name="ix_eval_pub_lock"),
    models.Index(fields=["type"], name="ix_eval_type"),
]

EVALUATION_GRADE_CONSTRAINTS = [
    models.UniqueConstraint(
        fields=["evaluation", "student"],
        name="uq_eval_grade_unique",
    ),
    models.CheckConstraint(
        check=models.Q(grade__gte=Decimal("1.0")) & models.Q(grade__lte=Decimal("7.0")),
        name="ck_grade_range_1_7",
    ),
]

EVALUATION_GRADE_INDEXES = [
    models.Index(fields=["evaluation"], name="ix_grade_evaluation"),
    models.Index(fields=["student"], name="ix_grade_student"),
    models.Index(fields=["status"], name="ix_grade_status"),
    models.Index(fields=["student", "evaluation"], name="ix_grade_student_eval"),
]

PERIOD_CLOSURE_CONSTRAINTS = [
    models.UniqueConstraint(
        fields=["course_subject", "period"],
        name="uq_period_closure_unique",
    ),
]

PERIOD_CLOSURE_INDEXES = [
    models.Index(fields=["course_subject", "period"], name="ix_closure_cs_period"),
    models.Index(fields=["is_closed"], name="ix_closure_closed"),
]
