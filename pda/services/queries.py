from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import models
from django.db.models import Exists, OuterRef, IntegerField, Case, When
from django.utils import timezone

from models.domain import (
    Device,
    UserPreference,
    Shortcut,
    FeedItem,
    FeedRead,
)


@dataclass
class QueryResult:
    ok: bool
    data: Any = None
    detail: str = ""


def _ok(data=None) -> QueryResult:
    return QueryResult(True, data=data)


def _fail(msg: str) -> QueryResult:
    return QueryResult(False, detail=msg)


# ---------------------------------
# Menú / accesos directos
# ---------------------------------
def get_menu_for_user(user) -> QueryResult:
    qs = Shortcut.objects.menu_for(user)
    return _ok(qs)


# ---------------------------------
# Feed
# ---------------------------------
def get_feed_for_user(*, user, limit: int = 50, include_dismissed: bool = False, include_read: bool = True) -> QueryResult:
    base_read = FeedRead.objects.filter(user=user, feed_item_id=OuterRef("pk"))
    is_read = Exists(base_read.filter(read_at__isnull=False))
    is_dismissed = Exists(base_read.filter(dismissed_at__isnull=False))
    is_pinned = Exists(base_read.filter(pinned=True))

    pr_rank = Case(
        When(priority="CRITICAL", then=models.Value(3)),
        When(priority="HIGH", then=models.Value(2)),
        When(priority="NORMAL", then=models.Value(1)),
        default=models.Value(0),
        output_field=IntegerField(),
    )

    qs = (
        FeedItem.objects.for_user(user)
        .annotate(read=is_read, dismissed=is_dismissed, pinned=is_pinned, priority_rank=pr_rank)
        .order_by(models.F("pinned").desc(), models.F("priority_rank").desc(), "-created_at", "-id")
    )

    if not include_dismissed:
        qs = qs.filter(dismissed=False)
    if not include_read:
        qs = qs.filter(read=False)

    return _ok(qs[:limit])


# ---------------------------------
# Dashboard: KPIs rápidos
# ---------------------------------
def get_dashboard_cards(*, user) -> QueryResult:
    now = timezone.now()
    dev_qs = Device.objects.for_user(user)
    total_devices = dev_qs.count()
    active_devices = dev_qs.filter(status="ACTIVE").count()
    recent_devices = dev_qs.filter(last_seen__gte=now - timezone.timedelta(hours=24)).count()

    feed_qs = FeedItem.objects.for_user(user)
    r = FeedRead.objects.filter(user=user, feed_item_id=OuterRef("pk"))
    unread = feed_qs.annotate(_r=Exists(r.filter(read_at__isnull=False))).filter(_r=False).count()
    high = feed_qs.filter(priority__in=["HIGH", "CRITICAL"]).count()

    cards = {
        "devices": {"total": total_devices, "active": active_devices, "recent_24h": recent_devices},
        "feed": {"unread": unread, "important": high},
    }
    return _ok(cards)


# ---------------------------------
# Preferencias
# ---------------------------------
def get_preferences_dict(*, user) -> QueryResult:
    prefs = UserPreference.objects.for_user(user).as_dict()
    return _ok(prefs)


# ---------------------------------
# Utilidades
# ---------------------------------
def get_device_by_uid(uid: str) -> QueryResult:
    dev = Device.objects.filter(device_uid=uid, is_deleted=False).first()
    if not dev:
        return _fail("Dispositivo no encontrado.")
    return _ok(dev)
