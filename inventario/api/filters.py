from __future__ import annotations

import django_filters
from django.db.models import Q

from ..models.domain import (
    ItemCategory,
    Item,
    Location,
    StockMove,
    Reservation,
    InventoryCount,
    InventoryCountLine,
)


class ItemCategoryFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = ItemCategory
        fields = ["q", "is_active", "parent"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(code__icontains=v) | Q(name__icontains=v))


class ItemFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    category = django_filters.NumberFilter(field_name="category_id")
    status = django_filters.CharFilter()
    uom = django_filters.CharFilter()
    track_lot = django_filters.BooleanFilter()
    track_expiry = django_filters.BooleanFilter()

    class Meta:
        model = Item
        fields = ["q", "category", "status", "uom", "track_lot", "track_expiry"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(sku__icontains=v) | Q(name__icontains=v))


class LocationFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    kind = django_filters.CharFilter()
    parent = django_filters.NumberFilter(field_name="parent_id")
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = Location
        fields = ["q", "kind", "parent", "is_active"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(code__icontains=v) | Q(name__icontains=v) | Q(path__icontains=v))


class StockMoveFilter(django_filters.FilterSet):
    item = django_filters.NumberFilter(field_name="item_id")
    type = django_filters.CharFilter()
    status = django_filters.CharFilter()
    from_location = django_filters.NumberFilter(field_name="from_location_id")
    to_location = django_filters.NumberFilter(field_name="to_location_id")
    batch_code = django_filters.CharFilter(lookup_expr="icontains")
    reference = django_filters.CharFilter(lookup_expr="icontains")
    created = django_filters.DateTimeFromToRangeFilter(field_name="created_at")
    done = django_filters.DateTimeFromToRangeFilter(field_name="done_at")

    class Meta:
        model = StockMove
        fields = [
            "item", "type", "status",
            "from_location", "to_location",
            "batch_code", "reference",
            "created", "done",
        ]


class ReservationFilter(django_filters.FilterSet):
    item = django_filters.NumberFilter(field_name="item_id")
    location = django_filters.NumberFilter(field_name="location_id")
    status = django_filters.CharFilter()
    target_ct = django_filters.NumberFilter(field_name="target_ct_id")
    target_id = django_filters.NumberFilter()
    created = django_filters.DateTimeFromToRangeFilter(field_name="created_at")
    expires = django_filters.DateTimeFromToRangeFilter(field_name="expires_at")

    class Meta:
        model = Reservation
        fields = ["item", "location", "status", "target_ct", "target_id", "created", "expires"]


class InventoryCountFilter(django_filters.FilterSet):
    location = django_filters.NumberFilter(field_name="location_id")
    status = django_filters.CharFilter()
    scheduled = django_filters.DateTimeFromToRangeFilter(field_name="scheduled_at")
    created = django_filters.DateTimeFromToRangeFilter(field_name="created_at")
    closed = django_filters.DateTimeFromToRangeFilter(field_name="closed_at")

    class Meta:
        model = InventoryCount
        fields = ["location", "status", "scheduled", "created", "closed"]


class InventoryCountLineFilter(django_filters.FilterSet):
    count = django_filters.NumberFilter(field_name="count_id")
    item = django_filters.NumberFilter(field_name="item_id")

    class Meta:
        model = InventoryCountLine
        fields = ["count", "item"]
