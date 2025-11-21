from __future__ import annotations

from django.db import models
from django.db.models import Q, F

from .domain import FF_ENVIRONMENTS, SETTING_TYPES, BANNER_LEVELS, MAINTENANCE_SCOPES


# =========================================================
# FeatureFlag
# =========================================================
FEATUREFLAG_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_ff_rollout_0_100",
        check=Q(rollout_percentage__gte=0) & Q(rollout_percentage__lte=100),
    ),
    models.CheckConstraint(
        name="ck_ff_env_valid",
        check=Q(environment__in=FF_ENVIRONMENTS),
    ),
    models.CheckConstraint(
        name="ck_ff_window_valid",
        check=Q(starts_at__isnull=True, ends_at__isnull=True)
        | Q(starts_at__isnull=True, ends_at__isnull=False)
        | Q(starts_at__isnull=False, ends_at__isnull=True)
        | Q(starts_at__lt=F("ends_at")),
    ),
]

FEATUREFLAG_INDEXES = [
    models.Index(fields=["environment", "is_enabled"], name="ix_ff_env_enabled"),
    models.Index(fields=["starts_at", "ends_at"], name="ix_ff_window"),
]


# =========================================================
# SystemSetting
# =========================================================
SYSTEMSETTING_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_set_type_valid",
        check=Q(type__in=SETTING_TYPES),
    ),
]
SYSTEMSETTING_INDEXES = [
    models.Index(fields=["type"], name="ix_set_type"),
    models.Index(fields=["created_at"], name="ix_set_created"),
]


# =========================================================
# BannerMessage
# =========================================================
BANNER_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_banner_level_valid",
        check=Q(level__in=BANNER_LEVELS),
    ),
    models.CheckConstraint(
        name="ck_banner_window_valid",
        check=Q(starts_at__isnull=True, ends_at__isnull=True)
        | Q(starts_at__isnull=True, ends_at__isnull=False)
        | Q(starts_at__isnull=False, ends_at__isnull=True)
        | Q(starts_at__lt=F("ends_at")),
    ),
]
BANNER_INDEXES = [
    models.Index(fields=["level"], name="ix_banner_level"),
    models.Index(fields=["starts_at", "ends_at"], name="ix_banner_window"),
]


# =========================================================
# MaintenanceWindow
# =========================================================
MAINTENANCE_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_maint_scope_valid",
        check=Q(scope__in=MAINTENANCE_SCOPES),
    ),
    models.CheckConstraint(
        name="ck_maint_window_valid",
        check=Q(starts_at__lt=F("ends_at")),
    ),
]
MAINTENANCE_INDEXES = [
    models.Index(fields=["scope"], name="ix_maint_scope"),
    models.Index(fields=["starts_at", "ends_at"], name="ix_maint_window"),
]


# =========================================================
# ApiToken
# =========================================================
APITOKEN_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_token_last4_len",
        check=Q(last4__regex=r"^[A-Za-z0-9]{0,8}$"),
    ),
]
APITOKEN_INDEXES = [
    models.Index(fields=["scope", "is_active"], name="ix_token_scope_active"),
    models.Index(fields=["expires_at"], name="ix_token_exp"),
]
