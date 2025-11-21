from __future__ import annotations

import django_filters
from django.db.models import Q

from ..models.domain import Device, UserPreference, Shortcut


class DeviceFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    platform = django_filters.CharFilter()
    status = django_filters.CharFilter()
    app_version = django_filters.CharFilter()
    last_seen = django_filters.DateTimeFromToRangeFilter(field_name="last_seen")
    user = django_filters.NumberFilter(field_name="user_id")

    class Meta:
        model = Device
        fields = ["q", "platform", "status", "app_version", "last_seen", "user"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(
            Q(name__icontains=v)
            | Q(brand__icontains=v)
            | Q(model__icontains=v)
            | Q(device_uid__icontains=v)
            | Q(os_version__icontains=v)
            | Q(app_version__icontains=v)
        )


class PreferenceFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    scope = django_filters.CharFilter()
    user = django_filters.NumberFilter(field_name="user_id")

    class Meta:
        model = UserPreference
        fields = ["q", "scope", "user"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(key__icontains=v) | Q(value__icontains=v))


class ShortcutFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    user = django_filters.NumberFilter(field_name="user_id")
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = Shortcut
        fields = ["q", "user", "is_active"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(title__icontains=v) | Q(url__icontains=v))
