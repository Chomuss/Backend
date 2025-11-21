from __future__ import annotations

from django.db import models
from django.db.models import Q, F

# =========================
# Enumeraciones
# =========================
CHANNELS = ("EMAIL", "SMS", "PUSH")

NOTIF_STATUSES = ("QUEUED", "PROCESSING", "SENT", "FAILED", "CANCELLED", "PAUSED")
NOTIF_PRIORITIES = ("LOW", "NORMAL", "HIGH", "CRITICAL")

ATTEMPT_STATUSES = ("OK", "FAIL")

# =========================
# NotificationTemplate
# =========================
TEMPLATE_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_ntpl_channel_valid",
        check=Q(channel__in=CHANNELS),
    ),
    models.CheckConstraint(
        name="ck_ntpl_version_ge_1",
        check=Q(version__gte=1),
    ),
]
TEMPLATE_INDEXES = [
    models.Index(fields=["code"], name="ix_ntpl_code"),
    models.Index(fields=["code", "locale", "-version"], name="ix_ntpl_code_loc_ver"),
    models.Index(fields=["channel", "is_active"], name="ix_ntpl_channel_active"),
    models.Index(fields=["created_at"], name="ix_ntpl_created"),
]

# =========================
# NotificationTopic
# =========================
TOPIC_CONSTRAINTS: list[models.CheckConstraint] = []
TOPIC_INDEXES = [
    models.Index(fields=["slug"], name="ix_ntopic_slug"),
    models.Index(fields=["is_active"], name="ix_ntopic_active"),
]

# =========================
# Subscription
# =========================
SUBSCRIPTION_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_nsub_has_user_or_recipient",
        check=Q(user__isnull=False) | ~Q(recipient=""),
    ),
    models.CheckConstraint(
        name="ck_nsub_channel_valid",
        check=Q(channel__in=CHANNELS),
    ),
]
SUBSCRIPTION_INDEXES = [
    models.Index(fields=["user", "topic"], name="ix_nsub_user_topic"),
    models.Index(fields=["recipient", "topic"], name="ix_nsub_recipient_topic"),
    models.Index(fields=["channel"], name="ix_nsub_channel"),
]

# =========================
# ChannelEndpoint
# =========================
ENDPOINT_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_nend_channel_valid",
        check=Q(channel__in=CHANNELS),
    ),
    models.CheckConstraint(
        name="ck_nend_rate_limit_nonneg",
        check=Q(rate_limit_per_minute__gte=0),
    ),
    models.CheckConstraint(
        name="ck_nend_daily_quota_nonneg",
        check=Q(daily_quota__gte=0),
    ),
]
ENDPOINT_INDEXES = [
    models.Index(fields=["channel", "is_active"], name="ix_nend_channel_active"),
    models.Index(fields=["is_default"], name="ix_nend_default"),
    models.Index(fields=["created_at"], name="ix_nend_created"),
]

# =========================
# Notification (outbox)
# =========================
NOTIF_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_noti_channel_valid",
        check=Q(channel__in=CHANNELS),
    ),
    models.CheckConstraint(
        name="ck_noti_status_valid",
        check=Q(status__in=NOTIF_STATUSES),
    ),
    models.CheckConstraint(
        name="ck_noti_priority_valid",
        check=Q(priority__in=NOTIF_PRIORITIES),
    ),
    models.CheckConstraint(
        name="ck_noti_retries_nonneg",
        check=Q(retries__gte=0),
    ),
    models.CheckConstraint(
        name="ck_noti_sent_ge_created",
        check=Q(sent_at__isnull=True) | Q(sent_at__gte=F("created_at")),
    ),
    models.CheckConstraint(
        name="ck_noti_sent_ts_if_sent",
        check=(Q(status="SENT") & Q(sent_at__isnull=False)) | ~Q(status="SENT"),
    ),
]
NOTIF_INDEXES = [
    models.Index(fields=["channel", "status"], name="ix_noti_channel_status"),
    models.Index(fields=["priority"], name="ix_noti_priority"),
    models.Index(fields=["scheduled_at"], name="ix_noti_scheduled"),
    models.Index(fields=["created_at"], name="ix_noti_created"),
    models.Index(fields=["recipient"], name="ix_noti_recipient"),
]

# =========================
# DeliveryAttempt
# =========================
ATTEMPT_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_nat_status_valid",
        check=Q(status__in=ATTEMPT_STATUSES),
    ),
    models.CheckConstraint(
        name="ck_nat_duration_nonneg",
        check=Q(duration_ms__gte=0),
    ),
    models.CheckConstraint(
        name="ck_nat_tried_ge_created",
        check=Q(tried_at__gte=F("created_at")),
    ),
]
ATTEMPT_INDEXES = [
    models.Index(fields=["notification", "-tried_at"], name="ix_nat_noti_when"),
    models.Index(fields=["provider", "provider_message_id"], name="ix_nat_provider_msg"),
]

# =========================
# Attachment
# =========================
ATTACHMENT_CONSTRAINTS = [
    models.CheckConstraint(name="ck_natt_size_nonneg", check=Q(size__gte=0)),
]
ATTACHMENT_INDEXES = [
    models.Index(fields=["notification"], name="ix_natt_noti"),
    models.Index(fields=["created_at"], name="ix_natt_created"),
]
