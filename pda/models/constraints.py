from __future__ import annotations

from django.db import models
from django.db.models import Q, F


# =========================
# Choices / Constantes
# =========================
PLATFORMS = ("ANDROID", "IOS", "WEB")
DEVICE_STATUSES = ("ACTIVE", "BLOCKED", "RETIRED")

PREF_SCOPES = ("USER", "APP", "GLOBAL")

FEED_PRIORITIES = ("LOW", "NORMAL", "HIGH", "CRITICAL")
FEED_TYPES = ("BANNER", "CARD", "ALERT", "REMINDER")


# =========================
# Índices y Constraints
# =========================

# ---- AppClient ----
APPCLIENT_INDEXES = [
    models.Index(fields=["platform", "package_id"], name="ix_pda_appclient_pkg"),
    models.Index(fields=["platform", "current_version"], name="ix_pda_appclient_ver"),
]
APPCLIENT_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_pda_appclient_platform",
        check=Q(platform__in=PLATFORMS),
    ),
]

# ---- Device ----
DEVICE_INDEXES = [
    models.Index(fields=["user", "platform"], name="ix_pda_device_user_plat"),
    models.Index(fields=["last_seen"], name="ix_pda_device_last_seen"),
    models.Index(fields=["status"], name="ix_pda_device_status"),
]
DEVICE_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_pda_device_platform",
        check=Q(platform__in=PLATFORMS),
    ),
    models.CheckConstraint(
        name="ck_pda_device_status",
        check=Q(status__in=DEVICE_STATUSES),
    ),
]

# ---- UserPreference ----
PREF_INDEXES = [
    models.Index(fields=["user", "scope", "key"], name="ix_pda_pref_user_key"),
]
PREF_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_pda_pref_scope",
        check=Q(scope__in=PREF_SCOPES),
    ),
]

# ---- Shortcut ----
SHORTCUT_INDEXES = [
    models.Index(fields=["is_active", "sort_order"], name="ix_pda_shortcut_active"),
]
SHORTCUT_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_pda_shortcut_sort_nonneg",
        check=Q(sort_order__gte=0),
    ),
    models.CheckConstraint(
        name="ck_pda_shortcut_link_present",
        check=Q(deeplink__isnull=False, deeplink__gt="") | Q(url__isnull=False, url__gt=""),
    ),
]

# ---- FeedItem ----
FEED_INDEXES = [
    models.Index(fields=["priority", "starts_at"], name="ix_pda_feed_prio"),
    models.Index(fields=["expires_at"], name="ix_pda_feed_exp"),
]
FEED_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_pda_feed_priority",
        check=Q(priority__in=FEED_PRIORITIES),
    ),
    models.CheckConstraint(
        name="ck_pda_feed_type",
        check=Q(type__in=FEED_TYPES),
    ),
    models.CheckConstraint(
        name="ck_pda_feed_window",
        check=Q(expires_at__isnull=True) | Q(starts_at__lt=F("expires_at")),
    ),
]

# ---- FeedRead ----
FEEDREAD_INDEXES = [
    models.Index(fields=["user", "feed_item"], name="ix_pda_feedread_user_item"),
    models.Index(fields=["read_at"], name="ix_pda_feedread_read"),
    models.Index(fields=["dismissed_at"], name="ix_pda_feedread_dismiss"),
]
FEEDREAD_CONSTRAINTS = []
