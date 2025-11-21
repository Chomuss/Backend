from __future__ import annotations

from django.db import models
from django.db.models import Q, F

# -----------------------------------------------------
# Contact
# -----------------------------------------------------
CONTACT_INDEXES = [
    models.Index(fields=["email"], name="ix_msgcontact_email"),
    models.Index(fields=["phone"], name="ix_msgcontact_phone"),
    models.Index(fields=["user"], name="ix_msgcontact_user"),
]


# -----------------------------------------------------
# Template
# -----------------------------------------------------
TEMPLATE_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_msgtpl_channel_valid",
        check=Q(channel__in=("EMAIL", "SMS", "WHATSAPP", "PUSH", "INAPP")),
    ),
]
TEMPLATE_INDEXES = [
    models.Index(fields=["code", "version"], name="ix_msgtpl_code_version"),
    models.Index(fields=["channel"], name="ix_msgtpl_channel"),
    models.Index(fields=["active"], name="ix_msgtpl_active"),
]


# -----------------------------------------------------
# Outbox
# -----------------------------------------------------
OUTBOX_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_msgout_channel_valid",
        check=Q(channel__in=("EMAIL", "SMS", "WHATSAPP", "PUSH", "INAPP")),
    ),
    models.CheckConstraint(
        name="ck_msgout_status_valid",
        check=Q(status__in=("PENDING", "SCHEDULED", "SENDING", "SENT", "FAILED", "CANCELLED", "BOUNCED")),
    ),
    models.CheckConstraint(
        name="ck_msgout_priority_valid",
        check=Q(priority__in=("LOW", "NORMAL", "HIGH", "URGENT")),
    ),
    models.CheckConstraint(
        name="ck_msgout_retries_bounds",
        check=Q(retries__gte=0) & Q(max_retries__gte=0) & Q(retries__lte=F("max_retries")),
    ),
]
OUTBOX_INDEXES = [
    models.Index(fields=["status"], name="ix_msgout_status"),
    models.Index(fields=["channel", "status"], name="ix_msgout_channel_status"),
    models.Index(fields=["scheduled_at"], name="ix_msgout_scheduled"),
    models.Index(fields=["created_at"], name="ix_msgout_created"),
    models.Index(fields=["dedup_key"], name="ix_msgout_dedup"),
    models.Index(fields=["campaign"], name="ix_msgout_campaign"),
]


# -----------------------------------------------------
# Inbox
# -----------------------------------------------------
INBOX_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_msgin_dir_valid",
        check=Q(direction__in=("IN", "OUT")),
    ),
    models.CheckConstraint(
        name="ck_msgin_channel_valid",
        check=Q(channel__in=("EMAIL", "SMS", "WHATSAPP", "PUSH", "INAPP")),
    ),
]
INBOX_INDEXES = [
    models.Index(fields=["received_at"], name="ix_msgin_received"),
    models.Index(fields=["channel"], name="ix_msgin_channel"),
    models.Index(fields=["external_id"], name="ix_msgin_external"),
]


# -----------------------------------------------------
# Attachments
# -----------------------------------------------------
ATTACHMENT_CONSTRAINTS = [
    models.CheckConstraint(name="ck_msgatt_size_nonneg", check=Q(size__gte=0)),
]
ATTACHMENT_INDEXES = [
    models.Index(fields=["message"], name="ix_msgatt_message"),
    models.Index(fields=["created_at"], name="ix_msgatt_created"),
]


# -----------------------------------------------------
# Delivery log
# -----------------------------------------------------
LOG_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_msglog_status_valid",
        check=Q(status__in=("PENDING", "SENDING", "SENT", "FAILED")),
    ),
    models.CheckConstraint(
        name="ck_msglog_duration_nonneg",
        check=Q(duration_ms__gte=0),
    ),
]
LOG_INDEXES = [
    models.Index(fields=["message", "attempt_no"], name="ix_msglog_msg_attempt"),
    models.Index(fields=["created_at"], name="ix_msglog_created"),
]


# -----------------------------------------------------
# Campaign
# -----------------------------------------------------
CAMPAIGN_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_msgcamp_channel_valid",
        check=Q(channel__in=("EMAIL", "SMS", "WHATSAPP", "PUSH", "INAPP")),
    ),
    models.CheckConstraint(
        name="ck_msgcamp_status_valid",
        check=Q(status__in=("DRAFT", "SCHEDULED", "RUNNING", "PAUSED", "COMPLETED", "CANCELLED")),
    ),
    models.CheckConstraint(
        name="ck_msgcamp_counts_nonneg",
        check=Q(total_targets__gte=0) & Q(sent_count__gte=0) & Q(fail_count__gte=0),
    ),
]
CAMPAIGN_INDEXES = [
    models.Index(fields=["status"], name="ix_msgcamp_status"),
    models.Index(fields=["scheduled_at"], name="ix_msgcamp_scheduled"),
    models.Index(fields=["created_at"], name="ix_msgcamp_created"),
]
