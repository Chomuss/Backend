from __future__ import annotations
from django.db import models
from django.db.models import Q, F

# ======================================================
# Observation
# ======================================================
OBSERVATION_CONSTRAINTS = [
    models.CheckConstraint(check=~Q(title=""),   name="ck_obs_title_not_blank"),
    models.CheckConstraint(check=~Q(summary=""), name="ck_obs_summary_not_blank"),
]
OBSERVATION_INDEXES = [
    models.Index(fields=["student", "-occurred_at"], name="ix_obs_student_time"),
    models.Index(fields=["status", "severity"], name="ix_obs_status_sev"),
    models.Index(fields=["sensitive", "visibility_scope"], name="ix_obs_sensitive_scope"),
    models.Index(fields=["created_at"], name="ix_obs_created"),
    models.Index(fields=["period"], name="ix_obs_period"),
    models.Index(fields=["assigned_to"], name="ix_obs_assigned"),
]

# ======================================================
# Attachment
# ======================================================
ATTACHMENT_CONSTRAINTS = [models.CheckConstraint(check=Q(size__gte=0), name="ck_obsatt_size_nonneg")]
ATTACHMENT_INDEXES = [
    models.Index(fields=["observation"], name="ix_obsatt_obs"),
    models.Index(fields=["created_at"],   name="ix_obsatt_created"),
]

# ======================================================
# FollowUp
# ======================================================
FOLLOWUP_CONSTRAINTS = [
    models.CheckConstraint(
        check=Q(due_at__isnull=True) | Q(due_at__gte=F("created_at")),
        name="ck_obsfup_due_ge_created",
    ),
]
FOLLOWUP_INDEXES = [
    models.Index(fields=["observation", "status"], name="ix_obsfup_obs_status"),
    models.Index(fields=["due_at"],                name="ix_obsfup_due"),
]

# ======================================================
# Action
# ======================================================
ACTION_CONSTRAINTS = [
    models.CheckConstraint(
        check=Q(due_at__isnull=True) | Q(due_at__gte=F("created_at")),
        name="ck_obsact_due_ge_created",
    ),
]
ACTION_INDEXES = [
    models.Index(fields=["observation", "type"], name="ix_obsact_obs_type"),
    models.Index(fields=["due_at"],              name="ix_obsact_due"),
]

# ======================================================
# Referral
# ======================================================
REFERRAL_INDEXES = [
    models.Index(fields=["observation", "type"],    name="ix_obsref_obs_type"),
    models.Index(fields=["target_ct", "target_id"], name="ix_obsref_target"),
]

# ======================================================
# RiskSnapshot
# ======================================================
RISKSNAPSHOT_CONSTRAINTS = [
    models.CheckConstraint(check=Q(score__gte=0) & Q(score__lte=100), name="ck_risk_score_0_100"),
    models.CheckConstraint(check=Q(level__in=("BAJO", "MEDIO", "ALTO")), name="ck_risk_level_valid"),
]
RISKSNAPSHOT_INDEXES = [
    models.Index(fields=["student", "period"], name="ix_risk_student_period"),
    models.Index(fields=["level"],             name="ix_risk_level"),
    models.Index(fields=["updated_at"],        name="ix_risk_updated"),
]
