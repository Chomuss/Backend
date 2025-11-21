from __future__ import annotations

import django_filters
from django.db.models import Q

from ..models.domain import Room, BlockDefinition, TimetableEntry, TimetableException


class RoomFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    min_capacity = django_filters.NumberFilter(field_name="capacity", lookup_expr="gte")
    max_capacity = django_filters.NumberFilter(field_name="capacity", lookup_expr="lte")
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = Room
        fields = ["q", "min_capacity", "max_capacity", "is_active"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(code__icontains=v) | Q(name__icontains=v))


class BlockFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    start_time = django_filters.TimeFilter()
    end_time = django_filters.TimeFilter()
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = BlockDefinition
        fields = ["q", "start_time", "end_time", "is_active"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(code__icontains=v) | Q(notes__icontains=v))


class TimetableEntryFilter(django_filters.FilterSet):
    period = django_filters.NumberFilter(field_name="period_id")
    course_subject = django_filters.NumberFilter(field_name="course_subject_id")
    teacher = django_filters.NumberFilter(field_name="teacher_id")
    room = django_filters.NumberFilter(field_name="room_id")
    block = django_filters.NumberFilter(field_name="block_id")
    day_of_week = django_filters.NumberFilter()
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = TimetableEntry
        fields = [
            "period",
            "course_subject",
            "teacher",
            "room",
            "block",
            "day_of_week",
            "is_active",
        ]


class ScheduleExceptionFilter(django_filters.FilterSet):
    timetable = django_filters.NumberFilter(field_name="timetable_id")
    date = django_filters.DateFromToRangeFilter()
    action = django_filters.CharFilter()

    class Meta:
        model = TimetableException
        fields = ["timetable", "date", "action"]
