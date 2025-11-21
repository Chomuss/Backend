from __future__ import annotations

import django_filters
from django.db.models import Q

from ..models.domain import FeatureFlag, SystemSetting, BannerMessage, MaintenanceWindow, ApiToken

class FeatureFlagFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    environment = django_filters.CharFilter()
    is_enabled = django_filters.BooleanFilter()

    class Meta:
        model = FeatureFlag
        fields = ["q", "environment", "is_enabled"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(slug__icontains=v) | Q(name__icontains=v) | Q(description__icontains=v))


class SettingFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    type = django_filters.CharFilter()
    is_secret = django_filters.BooleanFilter()

    class Meta:
        model = SystemSetting
        fields = ["q", "type", "is_secret"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(key__icontains=v) | Q(description__icontains=v))


class BannerFilter(django_filters.FilterSet):
    level = django_filters.CharFilter()
    active = django_filters.BooleanFilter(method="filter_active")

    class Meta:
        model = BannerMessage
        fields = ["level", "active"]

    def filter_active(self, queryset, name, value):
        if value is None:
            return queryset
        from django.utils import timezone
        now = timezone.now()
        qs = queryset.exclude(starts_at__isnull=False, starts_at__gt=now)\
                     .exclude(ends_at__isnull=False, ends_at__lt=now)
        return qs if value else queryset.exclude(id__in=qs.values("id"))


class MaintenanceFilter(django_filters.FilterSet):
    scope = django_filters.CharFilter()
    active = django_filters.BooleanFilter(method="filter_active")

    class Meta:
        model = MaintenanceWindow
        fields = ["scope", "active"]

    def filter_active(self, queryset, name, value):
        if value is None:
            return queryset
        from django.utils import timezone
        now = timezone.now()
        qs = queryset.filter(starts_at__lte=now, ends_at__gte=now)
        return qs if value else queryset.exclude(id__in=qs.values("id"))


class ApiTokenFilter(django_filters.FilterSet):
    scope = django_filters.CharFilter()
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = ApiToken
        fields = ["scope", "is_active"]

class SystemSettingFilter(django_filters.FilterSet):
    """
    Filtros para SystemSetting:
      - q: busca por key o description (icontains)
      - type: STRING|INT|BOOL|JSON|LIST|URL|EMAIL|SECRET
      - is_secret: True/False
      - created_at: rango de fechas (DateFromToRangeFilter)
    """
    q = django_filters.CharFilter(method="search")
    type = django_filters.CharFilter()
    is_secret = django_filters.BooleanFilter()
    created_at = django_filters.DateFromToRangeFilter()

    class Meta:
        model = SystemSetting
        fields = ["q", "type", "is_secret", "created_at"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(key__icontains=v) | Q(description__icontains=v))