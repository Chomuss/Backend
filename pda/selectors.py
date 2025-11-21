from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from .models.domain import Device, UserPreference, Shortcut, FeedItem, FeedRead


@dataclass
class FeedSlice:
    items: list[FeedItem]
    unread_count: int
    total: int


def _is_auth(user) -> bool:
    return bool(user) and bool(getattr(user, "is_authenticated", False))


def get_user_devices(user):
    """
    Dispositivos del usuario, ordenados por última actividad.
    """
    if not _is_auth(user):
        return Device.objects.none()
    return (
        Device.objects.filter(user=user, is_deleted=False)
        .order_by("-last_seen", "-updated_at", "-id")
    )


def get_user_shortcuts(user):
    """
    Accesos directos activos del usuario o globales (user=None).
    """
    base = Shortcut.objects.filter(is_active=True, is_deleted=False)
    if _is_auth(user):
        base = base.filter(Q(user=user) | Q(user__isnull=True))
    else:
        base = base.filter(user__isnull=True)
    return base.order_by("position", "id")


def get_user_preferences(user, scope: Optional[str] = None):
    """
    Preferencias del usuario (opcionalmente filtradas por scope).
    """
    if not _is_auth(user):
        return UserPreference.objects.none()
    qs = UserPreference.objects.filter(user=user)
    if scope:
        qs = qs.filter(scope=scope)
    return qs.order_by("key")


def get_feed_for_user(user, *, limit: int = 20, include_dismissed: bool = False) -> FeedSlice:
    """
    Feed activo para el usuario con anotaciones (is_read, is_dismissed, is_pinned).
    """
    now = timezone.now()
    base = (
        FeedItem.objects.filter(is_deleted=False)
        .filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now))
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gte=now))
    )

    if _is_auth(user):
        reads = FeedRead.objects.filter(user=user, feed_item=OuterRef("pk"))
        base = base.annotate(
            is_read=Exists(reads.filter(read_at__isnull=False)),
            is_dismissed=Exists(reads.filter(dismissed_at__isnull=False)),
            is_pinned=Exists(reads.filter(pinned=True)),
        )
        if not include_dismissed:
            base = base.filter(~Exists(reads.filter(dismissed_at__isnull=False)))
        unread_count = base.filter(is_read=False).count()
    else:
        unread_count = base.count()

    total = base.count()
    items = list(base.order_by("-priority", "-created_at", "-id")[:limit])
    return FeedSlice(items=items, unread_count=unread_count, total=total)


def get_unread_feed_count(user) -> int:
    """
    Conteo de elementos no leídos (activos y no descartados).
    """
    if not _is_auth(user):
        return 0
    now = timezone.now()
    reads = FeedRead.objects.filter(user=user, feed_item=OuterRef("pk"))

    qs = (
        FeedItem.objects.filter(is_deleted=False)
        .filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now))
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gte=now))
        .filter(~Exists(reads.filter(dismissed_at__isnull=False)))
        .filter(~Exists(reads.filter(read_at__isnull=False)))
    )
    return qs.count()
