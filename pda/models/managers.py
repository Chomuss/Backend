from __future__ import annotations

from datetime import timedelta

from django.db import models
from django.utils import timezone


# =========================
# Device
# =========================
class DeviceQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_deleted=False, status="ACTIVE")

    def blocked(self):
        return self.filter(is_deleted=False, status="BLOCKED")

    def retired(self):
        return self.filter(is_deleted=False, status="RETIRED")

    def by_user(self, user):
        uid = getattr(user, "id", user)
        return self.filter(user_id=uid)

    def platform(self, platform: str):
        return self.filter(platform=platform)

    def recent(self, minutes: int = 60):
        return self.filter(last_seen__gte=timezone.now() - timedelta(minutes=minutes))

    def stale(self, minutes: int = 7 * 24 * 60):
        return self.filter(last_seen__lt=timezone.now() - timedelta(minutes=minutes))


class DeviceManager(models.Manager):
    def get_queryset(self):
        return DeviceQuerySet(self.model, using=self._db)

    # Atajos convenientes
    def active(self):
        return self.get_queryset().active()

    def for_user(self, user):
        return self.get_queryset().by_user(user)


# =========================
# AppClient
# =========================
class AppClientQuerySet(models.QuerySet):
    def for_platform(self, platform: str):
        return self.filter(platform=platform)


class AppClientManager(models.Manager):
    def get_queryset(self):
        return AppClientQuerySet(self.model, using=self._db)

    def for_platform(self, platform: str):
        return self.get_queryset().for_platform(platform)


# =========================
# UserPreference
# =========================
class PreferenceQuerySet(models.QuerySet):
    def for_user(self, user):
        uid = getattr(user, "id", user)
        return self.filter(user_id=uid)

    def as_dict(self):
        return {row.key: row.value for row in self.only("key", "value")}


class UserPreferenceManager(models.Manager):
    def get_queryset(self):
        return PreferenceQuerySet(self.model, using=self._db)

    def for_user(self, user):
        return self.get_queryset().for_user(user)


# =========================
# Shortcut
# =========================
class ShortcutQuerySet(models.QuerySet):
    def visible(self):
        return self.filter(is_active=True)

    def for_user(self, user):
        qs = self.visible()
        if getattr(user, "is_staff", False):
            return qs

        try:
            return qs.exclude(audience__contains={"staff_only": True})
        except Exception:
            return qs


class ShortcutManager(models.Manager):
    def get_queryset(self):
        return ShortcutQuerySet(self.model, using=self._db)

    def menu_for(self, user):
        return self.get_queryset().for_user(user).order_by("sort_order", "title")


# =========================
# FeedItem
# =========================
class FeedItemQuerySet(models.QuerySet):
    def active_now(self):
        now = timezone.now()
        return self.filter(is_deleted=False).filter(
            models.Q(starts_at__isnull=True) | models.Q(starts_at__lte=now),
            models.Q(expires_at__isnull=True) | models.Q(expires_at__gte=now),
        )

    def for_user(self, user):
        qs = self.active_now()
        
        try:
            uid = getattr(user, "id", None)
            base = (
                models.Q(audience__isnull=True)
                | models.Q(audience={})
                | models.Q(audience__contains={"all": True})
            )
            if uid:
                base |= models.Q(audience__users__contains=[uid])
            if not getattr(user, "is_staff", False):
                qs = qs.exclude(audience__contains={"staff_only": True})
            return qs.filter(base)
        except Exception:
            return qs.filter(models.Q(audience__isnull=True) | models.Q(audience={}))

    def high_priority(self):
        return self.filter(priority__in=("HIGH", "CRITICAL"))


class FeedItemManager(models.Manager):
    def get_queryset(self):
        return FeedItemQuerySet(self.model, using=self._db)

    def for_user(self, user):
        return self.get_queryset().for_user(user)


# =========================
# FeedRead
# =========================
class FeedReadQuerySet(models.QuerySet):
    def for_user(self, user):
        uid = getattr(user, "id", user)
        return self.filter(user_id=uid)

    def unread_ids(self, user) -> list[int]:
        return list(
            self.for_user(user)
            .filter(read_at__isnull=True, dismissed_at__isnull=True)
            .values_list("feed_item_id", flat=True)
        )


class FeedReadManager(models.Manager):
    def get_queryset(self):
        return FeedReadQuerySet(self.model, using=self._db)

    def for_user(self, user):
        return self.get_queryset().for_user(user)
