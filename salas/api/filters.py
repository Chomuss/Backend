from __future__ import annotations

import django_filters
from django.db.models import Q

from ..models.domain import Space, Booking, SpaceClosure, OccupancyLog


class SpaceFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    kind = django_filters.CharFilter()
    building = django_filters.CharFilter()
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = Space
        fields = ["q", "kind", "building", "is_active"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(code__icontains=v) | Q(name__icontains=v) | Q(building__icontains=v))


class BookingFilter(django_filters.FilterSet):
    space = django_filters.NumberFilter(field_name="space_id")
    status = django_filters.CharFilter()
    start = django_filters.DateTimeFilter(field_name="start_at", lookup_expr="gte")
    end = django_filters.DateTimeFilter(field_name="end_at", lookup_expr="lte")

    class Meta:
        model = Booking
        fields = ["space", "status", "start", "end"]


class ClosureFilter(django_filters.FilterSet):
    space = django_filters.NumberFilter(field_name="space_id")
    starts = django_filters.DateTimeFromToRangeFilter(field_name="starts_at")

    class Meta:
        model = SpaceClosure
        fields = ["space", "starts"]


class OccupancyLogFilter(django_filters.FilterSet):
    space = django_filters.NumberFilter(field_name="space_id")
    booking = django_filters.NumberFilter(field_name="booking_id")
    start = django_filters.DateTimeFilter(field_name="start_at", lookup_expr="gte")
    end = django_filters.DateTimeFilter(field_name="end_at", lookup_expr="lte")
    source = django_filters.CharFilter()

    class Meta:
        model = OccupancyLog
        fields = ["space", "booking", "start", "end", "source"]
