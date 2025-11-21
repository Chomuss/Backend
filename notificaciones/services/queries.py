from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from datetime import date

from django.db.models import Count, Q
from django.utils import timezone

from ..models.domain import (
    NotificationTemplate,
    NotificationTopic,
    Subscription,
    ChannelEndpoint,
    Notification,
    DeliveryAttempt,
)


@dataclass
class QueryResult:
    ok: bool
    data: Any = None
    detail: str = ""


def _ok(data: Any = None) -> QueryResult:
    return QueryResult(True, data=data, detail="")


def _fail(msg: str) -> QueryResult:
    return QueryResult(False, data=None, detail=str(msg or ""))


# ---------------------------------
# Templates / Topics / Subs
# ---------------------------------
def list_templates(*, channel: str | None = None, q: str | None = None):
    qs = NotificationTemplate.objects.filter(is_active=True)
    if channel:
        qs = qs.filter(channel=channel)
    if q:
        qs = qs.filter(Q(code__icontains=q) | Q(name__icontains=q) | Q(body__icontains=q))
    return _ok(qs.order_by("code", "locale", "-version"))


def list_topics(*, active_only: bool = True):
    qs = NotificationTopic.objects.all()
    if active_only:
        qs = qs.filter(is_active=True)
    return _ok(qs.order_by("slug"))


def list_subscriptions(*, user_id: int | None = None, recipient: str | None = None, channel: str | None = None):
    qs = Subscription.objects.select_related("topic")
    if user_id:
        qs = qs.filter(user_id=user_id)
    if recipient:
        qs = qs.filter(recipient=recipient)
    if channel:
        qs = qs.filter(channel=channel)
    return _ok(qs.order_by("-changed_at", "-id"))


# ---------------------------------
# Endpoints
# ---------------------------------
def list_endpoints(*, channel: str | None = None, active_only: bool = False):
    qs = ChannelEndpoint.objects.all()
    if channel:
        qs = qs.filter(channel=channel)
    if active_only:
        qs = qs.filter(is_active=True)
    return _ok(qs.order_by("channel", "name"))


# ---------------------------------
# Outbox / stats
# ---------------------------------
def list_notifications(
    *,
    channel: str | None = None,
    status: str | None = None,
    recipient: str | None = None,
    since: date | None = None,
    until: date | None = None,
):
    qs = Notification.objects.select_related("topic", "template", "endpoint")
    if channel:
        qs = qs.filter(channel=channel)
    if status:
        qs = qs.filter(status=status)
    if recipient:
        qs = qs.filter(recipient=recipient)
    if since:
        qs = qs.filter(created_at__date__gte=since)
    if until:
        qs = qs.filter(created_at__date__lte=until)
    return _ok(qs.order_by("-created_at", "-id"))


def stats_daily(*, day: date | None = None):
    day = day or timezone.localdate()
    qs = (
        Notification.objects.filter(created_at__date=day)
        .values("channel", "status")
        .annotate(n=Count("id"))
        .order_by("channel", "status")
    )
    return _ok(list(qs))


def attempts_for_notification(*, notification_id: int):
    qs = DeliveryAttempt.objects.filter(notification_id=notification_id).order_by("-tried_at", "-id")
    return _ok(qs)
