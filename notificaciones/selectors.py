from __future__ import annotations

from datetime import timedelta
from typing import Any, Optional

from django.db.models import Count, Q
from django.utils import timezone

from .models.domain import (
    Notification,
    NotificationAttempt,
    ChannelConfig,
)

# ============================
# Notificaciones (lectura)
# ============================
def get_notification_detail(pk: int, *, include_attempts: bool = True) -> Optional[Notification]:
    qs = Notification.objects.select_related("channel", "user")
    if include_attempts:
        qs = qs.prefetch_related("attempts")
    return qs.filter(id=pk, is_deleted=False).first()


def list_notifications_for_user(
    *,
    user: Any,
    status: Optional[str] = None,
    channel: Optional[str] = None,
    priority: Optional[str] = None,
    scheduled_from: Optional[timezone.datetime] = None,
    scheduled_to: Optional[timezone.datetime] = None,
    search: Optional[str] = None,
):
    qs = Notification.objects.select_related("channel", "user").filter(is_deleted=False)

    if not getattr(user, "is_staff", False):
        qs = qs.filter(user_id=getattr(user, "id", None))

    if status:
        qs = qs.filter(status=status)
    if channel:
        qs = qs.filter(channel__type=channel)
    if priority:
        qs = qs.filter(priority=priority)
    if scheduled_from:
        qs = qs.filter(scheduled_at__gte=scheduled_from)
    if scheduled_to:
        qs = qs.filter(scheduled_at__lte=scheduled_to)
    if search:
        s = search.strip()
        if s:
            qs = qs.filter(
                Q(subject__icontains=s) |
                Q(to__icontains=s) |
                Q(metadata__icontains=s)
            )

    return qs.order_by("-created_at", "-id")


def list_pending_to_send(*, limit: int = 200):
    now = timezone.now()
    return (
        Notification.objects
        .select_related("channel")
        .filter(
            is_deleted=False,
            status__in=("QUEUED", "SENDING"),
            scheduled_at__lte=now,
            channel__is_active=True,
        )
        .order_by("scheduled_at", "id")[:limit]
    )


def list_recent_attempts(*, notification_id: int, limit: int = 50):
    return (
        NotificationAttempt.objects
        .filter(notification_id=notification_id)
        .order_by("-created_at", "-id")[:limit]
    )


# ============================
# Canales
# ============================
def list_channels(*, active_only: bool = False):
    qs = ChannelConfig.objects.all()
    if active_only:
        qs = qs.filter(is_active=True)
    return qs.order_by("type", "name")


def channel_stats(*, days: int = 30):
    since = timezone.now() - timedelta(days=days)
    return (
        NotificationAttempt.objects
        .filter(created_at__gte=since)
        .values("channel_id", "channel__type", "status")
        .annotate(total=Count("id"))
        .order_by("channel_id", "status")
    )
