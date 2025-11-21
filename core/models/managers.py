from __future__ import annotations

from functools import lru_cache
from typing import Any, Optional, TYPE_CHECKING

from django.db import models
from django.utils import timezone
from django.db.models import Q

if TYPE_CHECKING:
    from .domain import (
        FeatureFlag as FeatureFlagModel,
        SystemSetting as SystemSettingModel,
        BannerMessage as BannerMessageModel,
        MaintenanceWindow as MaintenanceWindowModel,
        ApiToken as ApiTokenModel,
    )

__all__ = [
    "FeatureFlagQS", "FeatureFlagManager",
    "SystemSettingQS", "SystemSettingManager",
    "BannerQS", "BannerManager",
    "MaintenanceQS", "MaintenanceManager",
    "ApiTokenQS", "ApiTokenManager",
]


# =========================================================
# FeatureFlag
# =========================================================
class FeatureFlagQS(models.QuerySet["FeatureFlagModel"]):
    def enabled(self) -> "FeatureFlagQS":
        return self.filter(is_enabled=True, is_deleted=False)

    def for_env(self, env: str) -> "FeatureFlagQS":
        return self.filter(environment=env)

    def active_now(self) -> "FeatureFlagQS":
        now = timezone.now()
        return self.enabled().filter(
            Q(starts_at__isnull=True) | Q(starts_at__lte=now),
            Q(ends_at__isnull=True) | Q(ends_at__gte=now),
        )


class FeatureFlagManager(models.Manager["FeatureFlagModel"]):
    def get_queryset(self) -> FeatureFlagQS:
        return FeatureFlagQS(self.model, using=self._db)

    def _is_active_instance(self, obj) -> bool:
        """Evalúa un flag sin depender de métodos del modelo (evita acoplar)."""
        if not obj or obj.is_deleted or not obj.is_enabled:
            return False
        now = timezone.now()
        if obj.starts_at and obj.starts_at > now:
            return False
        if obj.ends_at and obj.ends_at < now:
            return False
        return True

    def is_on(self, slug: str, env: str = "prod") -> bool:
        ff = self.get_queryset().for_env(env).filter(slug=slug).first()
        return self._is_active_instance(ff)

    @lru_cache(maxsize=1024)
    def cached_is_on(self, slug: str, env: str = "prod") -> bool:
        """Versión cacheada en memoria (invalidar con invalidate_cache())."""
        return self.is_on(slug, env)

    def invalidate_cache(self) -> None:
        try:
            self.cached_is_on.cache_clear()
        except Exception:
            pass

    def enable(self, slug: str, env: str = "prod", **defaults) -> "FeatureFlagModel":
        obj, _ = self.update_or_create(
            slug=slug, environment=env,
            defaults={**defaults, "is_enabled": True, "is_deleted": False},
        )
        self.invalidate_cache()
        return obj

    def disable(self, slug: str, env: str = "prod") -> int:
        n = self.get_queryset().filter(slug=slug, environment=env).update(is_enabled=False)
        self.invalidate_cache()
        return n

    def toggle(self, slug: str, env: str = "prod") -> bool:
        obj = self.get_queryset().filter(slug=slug, environment=env).first()
        if not obj:
            obj = self.enable(slug, env)
            return True
        obj.is_enabled = not obj.is_enabled
        obj.save(update_fields=["is_enabled", "updated_at"] if hasattr(obj, "updated_at") else ["is_enabled"])
        self.invalidate_cache()
        return obj.is_enabled


# =========================================================
# SystemSetting
# =========================================================
class SystemSettingQS(models.QuerySet["SystemSettingModel"]):
    def alive(self) -> "SystemSettingQS":
        return self.filter(is_deleted=False)


class SystemSettingManager(models.Manager["SystemSettingModel"]):
    def get_queryset(self) -> SystemSettingQS: 
        return SystemSettingQS(self.model, using=self._db)

    @lru_cache(maxsize=256)
    def get_cached(self, key: str) -> Optional["SystemSettingModel"]:
        return self.get_queryset().alive().filter(key=key).first()

    def value(self, key: str, default: Any = None) -> Any:
        obj = self.get_cached(key)
        return default if obj is None else obj.value

    def as_bool(self, key: str, default: bool = False) -> bool:
        obj = self.get_cached(key)
        return default if obj is None else obj.as_bool(default)

    def as_int(self, key: str, default: int = 0) -> int:
        obj = self.get_cached(key)
        return default if obj is None else obj.as_int(default)

    def as_str(self, key: str, default: str = "") -> str:
        obj = self.get_cached(key)
        return default if obj is None else obj.as_str(default)

    def invalidate_cache(self) -> None:
        try:
            self.get_cached.cache_clear()
        except Exception:
            pass


# =========================================================
# BannerMessage
# =========================================================
class BannerQS(models.QuerySet["BannerMessageModel"]):
    def active_now(self) -> "BannerQS":
        now = timezone.now()
        return self.filter(is_deleted=False).filter(
            Q(starts_at__isnull=True) | Q(starts_at__lte=now),
            Q(ends_at__isnull=True) | Q(ends_at__gte=now),
        )

    def for_audience(self, audience: Optional[str]) -> "BannerQS":
        """
        Filtra por audiencia si tu modelo tiene ese campo (por ejemplo: 'ALL','STUDENTS','STAFF').
        Si no existe, devuelve el queryset sin cambios.
        """
        try:
            self.model._meta.get_field("audience")
        except Exception:
            return self
        if audience:
            return self.filter(Q(audience="ALL") | Q(audience=audience))
        return self


class BannerManager(models.Manager["BannerMessageModel"]):
    def get_queryset(self) -> BannerQS: 
        return BannerQS(self.model, using=self._db)

    def active(self, audience: Optional[str] = None) -> BannerQS:
        return self.get_queryset().active_now().for_audience(audience)

    def current(self, audience: Optional[str] = None) -> Optional["BannerMessageModel"]:
        return self.active(audience).order_by("-priority", "-starts_at", "-id").first()

    def upcoming(self, limit: int = 10, audience: Optional[str] = None) -> BannerQS:
        now = timezone.now()
        qs = self.get_queryset().filter(is_deleted=False).filter(starts_at__gt=now)
        return qs.for_audience(audience).order_by("starts_at")[:limit]


# =========================================================
# MaintenanceWindow
# =========================================================
class MaintenanceQS(models.QuerySet["MaintenanceWindowModel"]):
    def active_now(self) -> "MaintenanceQS":
        now = timezone.now()
        return self.filter(is_deleted=False, starts_at__lte=now, ends_at__gte=now)

    def for_scope(self, scope: str = "ALL") -> "MaintenanceQS":
        return self.filter(Q(scope="ALL") | Q(scope=scope))

    def upcoming(self) -> "MaintenanceQS":
        now = timezone.now()
        return self.filter(is_deleted=False, starts_at__gt=now)


class MaintenanceManager(models.Manager["MaintenanceWindowModel"]):
    def get_queryset(self) -> MaintenanceQS: 
        return MaintenanceQS(self.model, using=self._db)

    def is_blocking(self, scope: str = "ALL") -> bool:
        return self.get_queryset().active_now().for_scope(scope).exists()

    def current_window(self, scope: str = "ALL") -> Optional["MaintenanceWindowModel"]:
        return (
            self.get_queryset()
            .active_now()
            .for_scope(scope)
            .order_by("ends_at")
            .first()
        )

    def next_window(self, scope: str = "ALL") -> Optional["MaintenanceWindowModel"]:
        return (
            self.get_queryset()
            .upcoming()
            .for_scope(scope)
            .order_by("starts_at")
            .first()
        )


# =========================================================
# ApiToken
# =========================================================
class ApiTokenQS(models.QuerySet["ApiTokenModel"]):
    def active(self) -> "ApiTokenQS":
        now = timezone.now()
        return self.filter(is_deleted=False, is_active=True).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gte=now)
        )


class ApiTokenManager(models.Manager["ApiTokenModel"]):
    def get_queryset(self) -> ApiTokenQS:
        return ApiTokenQS(self.model, using=self._db)

    def validate_hash(self, key_hash: str) -> Optional["ApiTokenModel"]:
        return self.get_queryset().active().filter(key_hash=key_hash).first()
