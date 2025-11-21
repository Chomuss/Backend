from __future__ import annotations

import django_filters
from django.db.models import Q

from ..models.domain import AuditEvent, AuditDailyStat, AuditChange


class AuditEventFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    since = django_filters.IsoDateTimeFilter(field_name="occurred_at", lookup_expr="gte")
    until = django_filters.IsoDateTimeFilter(field_name="occurred_at", lookup_expr="lte")

    app = django_filters.CharFilter()
    verb = django_filters.CharFilter()
    outcome = django_filters.CharFilter()
    severity = django_filters.CharFilter()

    actor = django_filters.NumberFilter(field_name="actor_id")
    username = django_filters.CharFilter(field_name="actor_username", lookup_expr="iexact")

    target_ct = django_filters.NumberFilter(field_name="target_ct_id")
    target_id = django_filters.NumberFilter(field_name="target_id")

    request_id = django_filters.CharFilter(lookup_expr="iexact")
    batch_id = django_filters.CharFilter(lookup_expr="iexact")

    class Meta:
        model = AuditEvent
        fields = [
            "q",
            "since",
            "until",
            "app",
            "verb",
            "outcome",
            "severity",
            "actor",
            "username",
            "target_ct",
            "target_id",
            "request_id",
            "batch_id",
        ]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(
            Q(object_repr__icontains=v)
            | Q(actor_username__icontains=v)
            | Q(user_agent__icontains=v)
            | Q(request_id__iexact=v)
            | Q(batch_id__iexact=v)
        )


class AuditDailyStatFilter(django_filters.FilterSet):
    date = django_filters.DateFromToRangeFilter()
    app = django_filters.CharFilter()
    verb = django_filters.CharFilter()
    outcome = django_filters.CharFilter()

    class Meta:
        model = AuditDailyStat
        fields = ["date", "app", "verb", "outcome"]


class AuditChangeFilter(django_filters.FilterSet):
    event = django_filters.NumberFilter(field_name="event_id")
    field = django_filters.CharFilter(lookup_expr="icontains")

    class Meta:
        model = AuditChange
        fields = ["event", "field"]
