from __future__ import annotations

from typing import Optional

from django.db.models import Q, QuerySet

from ..models.domain import FeatureFlag, SystemSetting, BannerMessage, MaintenanceWindow, ApiToken

def search_feature_flags(*, q: str | None = None, environment: str | None = None, enabled: bool | None = None) -> QuerySet[FeatureFlag]:
    qs = FeatureFlag.objects.filter(is_deleted=False)
    if q:
        qs = qs.filter(Q(slug__icontains=q) | Q(name__icontains=q) | Q(description__icontains=q))
    if environment:
        qs = qs.filter(environment=environment)
    if enabled is not None:
        qs = qs.filter(is_enabled=enabled)
    return qs.order_by("slug")

def list_settings(*, prefix: Optional[str] = None, type: Optional[str] = None, include_secrets: bool = False) -> QuerySet[SystemSetting]:
    qs = SystemSetting.objects.filter(is_deleted=False)
    if prefix:
        qs = qs.filter(key__istartswith=prefix)
    if type:
        qs = qs.filter(type=type)
    if not include_secrets:
        qs = qs.filter(is_secret=False)
    return qs.order_by("key")

def list_banners(*, active_only: bool = False) -> QuerySet[BannerMessage]:
    qs = BannerMessage.objects.filter(is_deleted=False).order_by("-created_at")
    if active_only:
        from django.utils import timezone
        now = timezone.now()
        qs = (qs.exclude(starts_at__isnull=False, starts_at__gt=now)
                .exclude(ends_at__isnull=False, ends_at__lt=now))
    return qs

def list_maintenance(*, active_only: bool = False, scope: Optional[str] = None) -> QuerySet[MaintenanceWindow]:
    qs = MaintenanceWindow.objects.filter(is_deleted=False).order_by("-starts_at")
    if scope:
        qs = qs.filter(scope=scope)
    if active_only:
        from django.utils import timezone
        now = timezone.now()
        qs = qs.filter(starts_at__lte=now, ends_at__gte=now)
    return qs

def list_tokens(*, scope: Optional[str] = None, active_only: bool = False) -> QuerySet[ApiToken]:
    qs = ApiToken.objects.filter(is_deleted=False).order_by("-created_at")
    if scope:
        qs = qs.filter(scope=scope)
    if active_only:
        qs = qs.filter(is_active=True)
    return qs
